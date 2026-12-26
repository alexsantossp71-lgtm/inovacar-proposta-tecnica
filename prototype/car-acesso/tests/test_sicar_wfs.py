import io
import json
from urllib.parse import parse_qs, urlparse

import pytest
import ssl

from app import sicar_wfs


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload
    def __enter__(self):
        return self
    def __exit__(self, *args):
        return False
    def read(self):
        return json.dumps(self.payload).encode()


def test_wfs_requires_municipality_and_builds_bounded_filter(monkeypatch):
    captured = {}
    def fake_urlopen(request, timeout, context=None):
        captured['url'] = request.full_url
        captured['timeout'] = timeout
        captured['context'] = context
        captured['user_agent'] = request.get_header('User-agent')
        return FakeResponse({'type': 'FeatureCollection', 'numberMatched': 1, 'features': [{
            'type': 'Feature', 'geometry': {'type': 'Polygon', 'coordinates': [[[0,0],[1,0],[1,1],[0,0]]]},
            'properties': {'cod_imovel': 'SP-1', 'municipio': 'Campinas', 'status_imovel': 'AT', 'area': 95.5}
        }]})
    monkeypatch.setattr(sicar_wfs, 'urlopen', fake_urlopen)
    result = sicar_wfs.fetch_property_perimeters('Campinas', status='AT', area_operator='>', area_hectares=80)
    query = parse_qs(urlparse(captured['url']).query)
    assert query['typeNames'] == ['sicar:sicar_imoveis_sp']
    assert query['CQL_FILTER'] == ["municipio ILIKE 'Campinas' AND status_imovel = 'AT' AND area > 80"]
    assert query['srsName'] == ['EPSG:4326']
    assert captured['timeout'] == 20
    assert captured['context'].check_hostname is True
    assert captured['context'].verify_mode == ssl.CERT_REQUIRED
    assert captured['context'].maximum_version == ssl.TLSVersion.TLSv1_2
    assert captured['context'].security_level == 1
    assert 'InovaCAR' in captured['user_agent']
    assert result['number_matched'] == 1
    assert result['features'][0]['properties']['feature_kind'] == 'property_perimeter'
    assert result['features'][0]['properties']['declared_area_ha'] == 95.5


def test_wfs_escapes_municipality_literal(monkeypatch):
    captured = {}
    def fake_urlopen(request, timeout, context=None):
        captured['url'] = request.full_url
        return FakeResponse({'type': 'FeatureCollection', 'numberMatched': 0, 'features': []})
    monkeypatch.setattr(sicar_wfs, 'urlopen', fake_urlopen)
    sicar_wfs.fetch_property_perimeters("O'Campo")
    query = parse_qs(urlparse(captured['url']).query)
    assert query['CQL_FILTER'] == ["municipio ILIKE 'O''Campo'"]


@pytest.mark.parametrize('kwargs', [
    {'status': 'INVALID'},
    {'area_operator': 'LIKE', 'area_hectares': 10},
    {'area_operator': '>', 'area_hectares': 0},
    {'limit': 101},
])
def test_wfs_rejects_unsafe_filters_and_limits(kwargs):
    with pytest.raises(ValueError):
        sicar_wfs.fetch_property_perimeters('Campinas', **kwargs)



def test_wfs_supports_exact_car_code_recovery_filter(monkeypatch):
    captured = {}
    def fake_urlopen(request, timeout, context=None):
        captured["url"] = request.full_url
        return FakeResponse({"type": "FeatureCollection", "numberMatched": 1, "features": [{
            "type": "Feature", "geometry": {"type": "Polygon", "coordinates": [[[0,0],[1,0],[1,1],[0,0]]]},
            "properties": {"cod_imovel": "SP-RECOVERY-1", "municipio": "Campinas", "area": 12.5},
        }]})
    monkeypatch.setattr(sicar_wfs, "urlopen", fake_urlopen)
    result = sicar_wfs.fetch_property_perimeters("Campinas", limit=1, property_codes=["SP-RECOVERY-1"])
    query = parse_qs(urlparse(captured["url"]).query)
    assert query["version"] == ["1.0.0"]
    assert query["typeName"] == ["sicar:sicar_imoveis_sp"]
    assert query["maxFeatures"] == ["1"]
    assert query["CQL_FILTER"] == ["cod_imovel = 'SP-RECOVERY-1'"]
    assert result["number_matched"] == 1
    assert result["features"][0]["properties"]["cod_imovel"] == "SP-RECOVERY-1"
