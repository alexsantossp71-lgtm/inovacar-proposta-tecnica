from pathlib import Path

from fastapi.testclient import TestClient

from app import db
from app.ingest import ingest_csv
from app.main import app


def test_query_and_export(tmp_path: Path, monkeypatch):
    database = tmp_path / "test.duckdb"
    monkeypatch.setattr(db, "DB_PATH", database)
    csv_file = tmp_path / "amostra.csv"
    csv_file.write_text(
        "codigo_imovel,uf,municipio,situacao,area_ha\n"
        "CAR-001,SP,Campinas,AT,12.5\n"
        "CAR-002,MG,Uberlandia,PE,20.0\n"
        "CAR-003,SP,Santos,AT,8.0\n",
        encoding="utf-8",
    )
    ingest_csv(csv_file, source_name="Amostra sintética de teste", source_license="Dados fictícios")
    client = TestClient(app)

    response = client.post("/api/v1/query", json={
        "filters": {"uf": "SP", "situacao": "AT"},
        "fields": ["codigo_imovel", "municipio", "area_ha"],
        "limit": 10,
        "offset": 0,
    })
    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] == 2
    assert [row["codigo_imovel"] for row in payload["records"]] == ["CAR-001", "CAR-003"]

    exported = client.get("/api/v1/export.csv?uf=SP&limit=10")
    assert exported.status_code == 200
    assert "CAR-001" in exported.text
    assert "CAR-002" not in exported.text

    filtered_export = client.post("/api/v1/export.csv", json={
        "filters": {"uf": "SP"},
        "fields": ["codigo_imovel", "municipio"],
    })
    assert filtered_export.status_code == 200
    assert "codigo_imovel,municipio" in filtered_export.text
    assert "CAR-001,Campinas" in filtered_export.text
    assert "CAR-002" not in filtered_export.text


def test_reject_unknown_filter(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "test.duckdb")
    csv_file = tmp_path / "amostra.csv"
    csv_file.write_text("codigo_imovel,uf\nCAR-001,SP\n", encoding="utf-8")
    ingest_csv(csv_file)
    client = TestClient(app)
    response = client.post("/api/v1/query", json={"filters": {"cpf": "123"}})
    assert response.status_code == 422



def test_stream_export_reads_multiple_batches(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "batch.duckdb")
    csv_file = tmp_path / "lote.csv"
    rows = ["codigo_imovel,uf"] + [f"CAR-{index:04d},SP" for index in range(2001)]
    csv_file.write_text("\n".join(rows) + "\n", encoding="utf-8")
    ingest_csv(csv_file, source_name="Amostra sintética de lote", source_license="Dados fictícios")

    client = TestClient(app)
    response = client.post("/api/v1/export.csv", json={
        "filters": {"uf": "SP"},
        "fields": ["codigo_imovel"],
    })

    assert response.status_code == 200
    exported_rows = response.text.splitlines()
    assert len(exported_rows) == 2002
    assert exported_rows[1] == "CAR-0000"
    assert exported_rows[-1] == "CAR-2000"
