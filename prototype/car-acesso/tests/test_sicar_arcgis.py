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
    assert result["features"][0]["properties"]["declared_area_ha"] == 95.5
    assert result["crs"] == "EPSG:4326"
    assert result["number_matched"] == 42


@pytest.mark.parametrize("kwargs", [
    {"uf": "RJ"},
    {"status": "INVALID"},
    {"area_operator": "LIKE", "area_hectares": 10},
    {"area_operator": ">", "area_hectares": 0},
    {"limit": 101},
])
def test_ibama_arcgis_rejects_unsupported_or_unsafe_arguments(kwargs):
    with pytest.raises(ValueError):
        sicar_arcgis.fetch_property_perimeters("Campinas", **kwargs)
