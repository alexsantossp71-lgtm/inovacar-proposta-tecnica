from app.mapbiomas_api import campinas_series


def test_campinas_series_returns_complete_municipal_collection_11():
    result = campinas_series(start_year=1985, end_year=2025)
    assert result["ibge_code"] == "3509502"
    assert result["scope"] == "municipal"
    assert result["property_level"] is False
    assert result["years"][0] == 1985
    assert result["years"][-1] == 2025
    assert len(result["years"]) == 41
    assert all(len(values) == 41 for values in result["series"].values())
    assert round(result["series"]["Natural"][0], 1) == 7381.3
    assert round(result["series"]["Natural"][-1], 1) == 8903.4
    assert round(result["series"]["Antropic"][0], 1) == 71810.5
    assert round(result["series"]["Antropic"][-1], 1) == 70393.9
    assert result["ingestion_status"] == "published_in_application"
    assert len(result["limitations"]) >= 3


def test_campinas_series_supports_year_range():
    result = campinas_series(start_year=2000, end_year=2002)
    assert result["years"] == [2000, 2001, 2002]
    assert all(len(values) == 3 for values in result["series"].values())
    assert result["change_ha"]["Natural"] == round(
        result["series"]["Natural"][-1] - result["series"]["Natural"][0], 1
    )


def test_campinas_series_rejects_reversed_year_range():
    from fastapi import HTTPException
    import pytest

    with pytest.raises(HTTPException) as error:
        campinas_series(start_year=2020, end_year=2000)
    assert error.value.status_code == 422
