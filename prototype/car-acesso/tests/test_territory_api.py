from __future__ import annotations

import io
import json

import pytest
from fastapi import HTTPException

from app import territory_api


class _Response(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


def test_campinas_utb_utr_returns_complete_public_reference_layer(monkeypatch):
    calls = []

    def fake_urlopen(request, timeout):
        from urllib.parse import parse_qs, urlparse
        params = parse_qs(urlparse(request.full_url).query)
        calls.append(params)
        if params.get("returnCountOnly") == ["true"]:
            return _Response(json.dumps({"count": 2}).encode())
        return _Response(json.dumps({
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "id": 1,
                    "geometry": {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 0]]]},
                    "properties": {"FID": 1, "UTB_SIGLA": "UTB-01", "DENOMINACA": "Unidade Teste", "DENSIDADE_": 10.5},
                },
                {
                    "type": "Feature",
                    "id": 2,
                    "geometry": {"type": "MultiPolygon", "coordinates": [[[[1, 1], [2, 1], [2, 2], [1, 1]]]]},
                    "properties": {"FID": 2, "UTB_SIGLA": "UTR-01", "DENOMINACA": "Unidade Rural", "DENSIDADE_": None},
                },
            ],
        }).encode())

    monkeypatch.setattr(territory_api, "urlopen", fake_urlopen)
    result = territory_api.campinas_utb_utr()

    assert len(calls) == 2
    assert result["coverage"]["complete"] is True
    assert result["coverage"]["returned_count"] == 2
    assert result["coverage"]["usable_as_property_search_filter"] is False
    assert result["features"][0]["properties"]["territorial_unit_name"] == "Unidade Teste"
    assert result["features"][0]["properties"]["validated_as_legal_neighborhood"] is False


def test_campinas_utb_utr_rejects_incomplete_transfer(monkeypatch):
    def fake_urlopen(request, timeout):
        from urllib.parse import parse_qs, urlparse
        params = parse_qs(urlparse(request.full_url).query)
        if params.get("returnCountOnly") == ["true"]:
            return _Response(json.dumps({"count": 1}).encode())
        return _Response(json.dumps({
            "exceededTransferLimit": True,
            "features": [],
        }).encode())

    monkeypatch.setattr(territory_api, "urlopen", fake_urlopen)
    with pytest.raises(HTTPException) as exc:
        territory_api.campinas_utb_utr()
    assert exc.value.status_code == 502


def test_campinas_utb_utr_rejects_schema_drift(monkeypatch):
    def fake_urlopen(request, timeout):
        from urllib.parse import parse_qs, urlparse
        params = parse_qs(urlparse(request.full_url).query)
        if params.get("returnCountOnly") == ["true"]:
            return _Response(json.dumps({"count": 1}).encode())
        return _Response(json.dumps({
            "features": [{
                "type": "Feature",
                "geometry": {"type": "Polygon", "coordinates": []},
                "properties": {"FID": 1, "UTB_SIGLA": "01"},
            }],
        }).encode())

    monkeypatch.setattr(territory_api, "urlopen", fake_urlopen)
    with pytest.raises(HTTPException) as exc:
        territory_api.campinas_utb_utr()
    assert exc.value.status_code == 502


def test_repair_mojibake_in_source_names():
    assert territory_api._repair_mojibake("Joaquim EgÃ­dio") == "Joaquim Egídio"
    assert territory_api._repair_mojibake("UTR - Gargantilha / Sousas / Joaquim EgÃ­dio") == "UTR - Gargantilha / Sousas / Joaquim Egídio"
    assert territory_api._repair_mojibake("Joaquim Egídio") == "Joaquim Egídio"
    assert territory_api._repair_mojibake("Unidade sem acento") == "Unidade sem acento"
