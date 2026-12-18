from pathlib import Path


def test_homepage_initial_map_requests_explicit_campinas_scope():
    page = Path(__file__).parents[1] / "app" / "static" / "index.html"
    html = page.read_text(encoding="utf-8")

    assert 'fetchCoveragePageWithRetry("/api/v1/coverage/map?municipality=Campinas&uf=SP&offset="+offset+"&limit="+pageSize)' in html
    assert "async function fetchCoveragePageWithRetry(url,maxAttempts=3)" in html
    assert "response.status!==503" in html
    assert "attempt===maxAttempts" in html
    assert "attempt*1000" in html
