from __future__ import annotations

import hashlib
import io
import zipfile
from pathlib import Path

import pytest

from scripts.obter_estatisticas_mapbiomas import (
    AcquisitionError,
    download_file,
    inspect_xlsx,
)


def _make_xlsx(path: Path) -> None:
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", "<Types xmlns='http://schemas.openxmlformats.org/package/2006/content-types'/>")
        archive.writestr(
            "xl/workbook.xml",
            """<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"
                xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
                <sheets><sheet name="Cobertura municipal" sheetId="1" r:id="rId1"/></sheets>
            </workbook>""",
        )
        archive.writestr(
            "xl/_rels/workbook.xml.rels",
            """<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
                <Relationship Id="rId1" Target="worksheets/sheet1.xml"
                Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet"/>
            </Relationships>""",
        )
        archive.writestr(
            "xl/sharedStrings.xml",
            """<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
                <si><t>CD_MUN</t></si><si><t>ano</t></si><si><t>classe</t></si><si><t>area_ha</t></si>
            </sst>""",
        )
        archive.writestr(
            "xl/worksheets/sheet1.xml",
            """<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
                <dimension ref="A1:D2"/><sheetData>
                <row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c>
                <c r="C1" t="s"><v>2</v></c><c r="D1" t="s"><v>3</v></c></row>
                <row r="2"><c r="A2"><v>3509502</v></c><c r="B2"><v>2025</v></c>
                <c r="C2" t="inlineStr"><is><t>Formação florestal</t></is></c><c r="D2"><v>123.45</v></c></row>
                </sheetData></worksheet>""",
        )


def test_inspects_workbook_sheets_dimensions_and_header_preview(tmp_path):
    archive = tmp_path / "sample.zip"
    _make_xlsx(archive)

    result = inspect_xlsx(archive)

    assert result["sheet_count"] == 1
    assert result["sheets"][0]["name"] == "Cobertura municipal"
    assert result["sheets"][0]["dimension"] == "A1:D2"
    assert [cell["value"] for cell in result["sheets"][0]["preview_first_5_rows"][0]] == [
        "CD_MUN", "ano", "classe", "area_ha"
    ]
    assert result["sheets"][0]["preview_first_5_rows"][1][2]["value"] == "Formação florestal"



def test_inspects_xlsx_nested_inside_outer_zip(tmp_path):
    inner_path = tmp_path / "inner.xlsx"
    _make_xlsx(inner_path)
    outer_path = tmp_path / "outer.zip"
    with zipfile.ZipFile(outer_path, "w", compression=zipfile.ZIP_DEFLATED) as outer:
        outer.writestr("MAPBIOMAS_BRAZIL-COL.11-BIOME_STATE_MUNICIPALITY.xlsx", inner_path.read_bytes())

    result = inspect_xlsx(outer_path)

    assert result["container_member"] == "MAPBIOMAS_BRAZIL-COL.11-BIOME_STATE_MUNICIPALITY.xlsx"
    assert result["sheet_count"] == 1
    assert result["sheets"][0]["dimension"] == "A1:D2"

def test_rejects_zip_with_path_traversal(tmp_path):
    archive_path = tmp_path / "unsafe.zip"
    with zipfile.ZipFile(archive_path, "w") as archive:
        archive.writestr("[Content_Types].xml", "x")
        archive.writestr("xl/workbook.xml", "x")
        archive.writestr("xl/_rels/workbook.xml.rels", "x")
        archive.writestr("../outside.txt", "no")

    with pytest.raises(AcquisitionError, match="inseguro"):
        inspect_xlsx(archive_path)


def test_download_streams_file_and_returns_sha256(tmp_path, monkeypatch):
    payload = bytes.fromhex("504b0304") + b"test-zip-payload"

    class Headers:
        def get(self, key):
            return "application/zip" if key == "Content-Type" else None

    class Response(io.BytesIO):
        headers = Headers()

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            self.close()

    class Opener:
        def open(self, *_args, **_kwargs):
            return Response(payload)

    monkeypatch.setattr(
        "scripts.obter_estatisticas_mapbiomas.urllib.request.build_opener",
        lambda *_args, **_kwargs: Opener(),
    )
    destination = tmp_path / "dataset.zip"

    result = download_file("https://example.invalid/dataset.zip", destination)

    assert destination.read_bytes() == payload
    assert result == {"bytes": len(payload), "sha256": hashlib.sha256(payload).hexdigest()}
    assert not destination.with_suffix(".zip.part").exists()


def test_download_rejects_html_confirmation_page(tmp_path, monkeypatch):
    class Headers:
        def get(self, key):
            return "text/html" if key == "Content-Type" else None

    class Response(io.BytesIO):
        headers = Headers()

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            self.close()

    class Opener:
        def open(self, *_args, **_kwargs):
            return Response(b"<html>confirm</html>")

    monkeypatch.setattr(
        "scripts.obter_estatisticas_mapbiomas.urllib.request.build_opener",
        lambda *_args, **_kwargs: Opener(),
    )

    with pytest.raises(AcquisitionError, match="HTML"):
        download_file("https://example.invalid/file", tmp_path / "dataset.zip")



def test_download_follows_google_drive_hidden_confirmation_form(tmp_path, monkeypatch):
    payload = bytes.fromhex("504b0304") + b"confirmed-zip"

    class Headers:
        def __init__(self, content_type):
            self.content_type = content_type

        def get(self, key):
            return self.content_type if key == "Content-Type" else None

    class Response(io.BytesIO):
        def __init__(self, body, content_type, url="https://drive.google.com/uc?export=download&id=public-id"):
            super().__init__(body)
            self.headers = Headers(content_type)
            self.url = url

        def geturl(self):
            return self.url

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            self.close()

    class Opener:
        def __init__(self):
            self.requests = []

        def open(self, request, timeout):
            self.requests.append(request)
            if len(self.requests) == 1:
                page = (
                    '<html><form action="https://drive.usercontent.google.com/download" method="get">'
                    '<input type="hidden" name="id" value="public-id">'
                    '<input type="hidden" name="export" value="download">'
                    '<input type="hidden" name="confirm" value="confirm-token">'
                    '</form></html>'
                ).encode()
                return Response(page, "text/html")
            return Response(payload, "application/zip")

    opener = Opener()
    monkeypatch.setattr(
        "scripts.obter_estatisticas_mapbiomas.urllib.request.build_opener",
        lambda *_args, **_kwargs: opener,
    )
    destination = tmp_path / "dataset.zip"

    result = download_file(
        "https://drive.google.com/uc?export=download&id=public-id",
        destination,
    )

    assert destination.read_bytes() == payload
    assert result["bytes"] == len(payload)
    assert len(opener.requests) == 2
    assert "confirm=confirm-token" in opener.requests[1].full_url
    assert "id=public-id" in opener.requests[1].full_url

def test_default_download_uses_official_mapbiomas_source():
    from scripts.obter_estatisticas_mapbiomas import SOURCE_PAGE, SOURCE_URL

    assert SOURCE_PAGE.startswith("https://brasil.mapbiomas.org/")
    assert "drive.google.com/uc?export=download" in SOURCE_URL
    assert "1otOqymHuixvkRGVl65zTTNyfaHo46Gqk" in SOURCE_URL
