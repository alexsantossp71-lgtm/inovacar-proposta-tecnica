import json
import ssl
from urllib.parse import parse_qs, urlparse

import pytest

from app import sicar_arcgis


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return json.dumps(self.payload).encode()


def test_ibama_arcgis_queries_sp_perimeters_with_verified_tls(monkeypatch):
    captured = {}

    def fake_urlopen(request, timeout, context=None):
        captured.setdefault("requests", []).append(request.full_url)
        captured["timeout"] = timeout
        captured["context"] = context
        captured["user_agent"] = request.get_header("User-agent")
        query = parse_qs(urlparse(request.full_url).query)
        if query.get("returnCountOnly") == ["true"]:
            return FakeResponse({"count": 42})
        captured["feature_url"] = request.full_url
        return FakeResponse({
            "type": "FeatureCollection",
            "features": [{
                "type": "Feature",
                "geometry": {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 0]]]},
                "properties": {
                    "cod_imovel": "CAR-1",
                    "nom_municipio": "Campinas",
                    "cod_uf": "SP",
                    "ind_status_imovel": "AT",
                    "num_area_imovel": 95.5,
                    "num_modulo_fiscal": 1.2,
                    "ultimo_valido": 1,
                },
            }],
        })

    monkeypatch.setattr(sicar_arcgis, "urlopen", fake_urlopen)
    result = sicar_arcgis.fetch_property_perimeters(
        "Campinas", status="AT", area_operator=">", area_hectares=80
    )
    query = parse_qs(urlparse(captured["feature_url"]).query)

    assert captured["feature_url"].startswith(sicar_arcgis.SERVICE_ROOT + "/1/query?")
    assert query["where"] == ["UPPER(nom_municipio) = UPPER('Campinas') AND ind_status_imovel = 'AT' AND num_area_imovel > 80"]
    assert query["outSR"] == ["4326"]
    assert query["f"] == ["geojson"]
    assert query["returnGeometry"] == ["true"]
    assert captured["timeout"] == 25
    assert captured["context"].check_hostname is True
    assert captured["context"].verify_mode == ssl.CERT_REQUIRED
    assert "InovaCAR" in captured["user_agent"]
    assert result["features"][0]["properties"]["cod_imovel"] == "CAR-1"
    assert result["features"][0]["properties"]["feature_kind"] == "property_perimeter"
    assert result["features"][0]["properties"]["declared_area_source_value"] == 95.5
    assert result["features"][0]["properties"]["declared_area_unit"] == "not_verified"
    assert result["crs"] == "EPSG:4326"
    assert result["number_matched"] == 42


@pytest.mark.parametrize("kwargs", [
    {"status": "INVALID"},
    {"area_operator": "LIKE", "area_hectares": 10},
    {"area_operator": ">", "area_hectares": 0},
    {"limit": 2001},
])
def test_ibama_arcgis_rejects_unsupported_or_unsafe_arguments(kwargs):
    with pytest.raises(ValueError):
        sicar_arcgis.fetch_property_perimeters("Campinas", **kwargs)


def test_national_ibama_layer_catalog_covers_27_federative_units():
    assert len(sicar_arcgis.LAYER_ID_BY_UF) == 27
    assert sicar_arcgis.LAYER_ID_BY_UF["SP"] == 1
    assert sicar_arcgis.LAYER_ID_BY_UF["RJ"] == 8
    assert sicar_arcgis.LAYER_ID_BY_UF["AC"] == 26


def test_ibge_resolves_municipality_to_uf_without_accents(monkeypatch):
    def fake_urlopen(request, timeout, context=None):
        assert "municipios?nome=Sao+Paulo" in request.full_url
        return FakeResponse([{
            "nome": "São Paulo",
            "microrregiao": {"mesorregiao": {"UF": {"sigla": "SP"}}},
        }])

    monkeypatch.setattr(sicar_arcgis, "urlopen", fake_urlopen)
    assert sicar_arcgis.resolve_municipality_uf("Sao Paulo") == "SP"


def test_ibge_refuses_ambiguous_municipality(monkeypatch):
    def fake_urlopen(request, timeout, context=None):
        return FakeResponse([
            {"nome": "Bom Jesus", "microrregiao": {"mesorregiao": {"UF": {"sigla": "PI"}}}},
            {"nome": "Bom Jesus", "microrregiao": {"mesorregiao": {"UF": {"sigla": "RS"}}}},
        ])

    monkeypatch.setattr(sicar_arcgis, "urlopen", fake_urlopen)
    with pytest.raises(ValueError, match="não encontrado de forma única"):
        sicar_arcgis.resolve_municipality_uf("Bom Jesus")


def test_arcgis_pushes_car_code_filter_to_server_using_post(monkeypatch):
    captured = []

    def fake_urlopen(request, timeout, context=None):
        captured.append(request)
        query = parse_qs(request.data.decode("utf-8") if request.data else urlparse(request.full_url).query)
        if query.get("returnCountOnly") == ["true"]:
            return FakeResponse({"count": 1})
        return FakeResponse({
            "type": "FeatureCollection",
            "features": [{
                "type": "Feature",
                "geometry": {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 0]]]},
                "properties": {"cod_imovel": "CAR-APP-1", "nom_municipio": "Campinas", "cod_uf": "SP"},
            }],
        })

    monkeypatch.setattr(sicar_arcgis, "urlopen", fake_urlopen)
    result = sicar_arcgis.fetch_property_perimeters(
        "Campinas", uf="SP", property_codes=["CAR-APP-1", "CAR-APP-2"]
    )
    assert len(captured) == 2
    assert all(request.get_method() == "POST" for request in captured)
    where = parse_qs(captured[0].data.decode("utf-8"))["where"][0]
    assert "cod_imovel IN ('CAR-APP-1','CAR-APP-2')" in where
    assert result["number_matched"] == 1
    assert [f["properties"]["cod_imovel"] for f in result["features"]] == ["CAR-APP-1"]


def test_arcgis_rejects_invalid_car_code_filter(monkeypatch):
    with pytest.raises(ValueError, match="códigos CAR"):
        sicar_arcgis.fetch_property_perimeters("Campinas", property_codes=[])
    with pytest.raises(ValueError, match="códigos CAR"):
        sicar_arcgis.fetch_property_perimeters("Campinas", property_codes=["CAR-1", "CAR-1"])


def test_arcgis_viewport_query_uses_bbox_and_skips_count(monkeypatch):
    captured = []

    def fake_urlopen(request, timeout, context=None):
        captured.append(request)
        query = parse_qs(request.data.decode("utf-8") if request.data else urlparse(request.full_url).query)
        return FakeResponse({
            "type": "FeatureCollection",
            "features": [{
                "type": "Feature",
                "geometry": {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 0]]]},
                "properties": {"cod_imovel": "CAR-VIEW-1", "nom_municipio": "Campinas", "cod_uf": "SP"},
            }],
        })

    monkeypatch.setattr(sicar_arcgis, "urlopen", fake_urlopen)
    result = sicar_arcgis.fetch_property_perimeters(
        "Campinas", property_codes=["CAR-VIEW-1"], bbox=(-47.2, -23.1, -46.8, -22.7),
        return_geometry=True, include_count=False, generalization_tolerance=0.0002,
    )
    assert len(captured) == 1
    query = parse_qs(captured[0].data.decode("utf-8"))
    assert query["returnGeometry"] == ["true"]
    assert query["geometryType"] == ["esriGeometryEnvelope"]
    assert query["spatialRel"] == ["esriSpatialRelIntersects"]
    assert query["inSR"] == ["4326"]
    assert query["maxAllowableOffset"] == ["0.0002"]
    assert result["number_matched"] is None
    assert result["number_returned"] == 1


def test_arcgis_attribute_only_query_retains_property_profiles(monkeypatch):
    captured = []

    def fake_urlopen(request, timeout, context=None):
        captured.append(request)
        query = parse_qs(request.data.decode("utf-8") if request.data else urlparse(request.full_url).query)
        if query.get("returnCountOnly") == ["true"]:
            return FakeResponse({"count": 1})
        return FakeResponse({
            "type": "FeatureCollection",
            "features": [{
                "type": "Feature", "geometry": None,
                "properties": {"cod_imovel": "CAR-ATTR-1", "nom_municipio": "Campinas", "cod_uf": "SP"},
            }],
        })

    monkeypatch.setattr(sicar_arcgis, "urlopen", fake_urlopen)
    result = sicar_arcgis.fetch_property_perimeters(
        "Campinas", property_codes=["CAR-ATTR-1"], return_geometry=False,
    )
    assert result["features"][0]["geometry"] is None
    assert result["features"][0]["properties"]["cod_imovel"] == "CAR-ATTR-1"
    assert len(captured) == 2
