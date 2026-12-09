import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

from ai import websearch  # noqa: E402


class FakeResponse:
    def __init__(self, payload):
        self._payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self._payload


def test_disabled_without_key(monkeypatch):
    monkeypatch.setattr(websearch.settings, "tavily_api_key", "")
    assert websearch.enabled() is False
    assert websearch.search("garansi xiaomi") == []


def test_search_parses_and_filters_tavily_results(monkeypatch):
    monkeypatch.setattr(websearch.settings, "tavily_api_key", "tvly-test")
    monkeypatch.setattr(websearch.settings, "web_search_enabled", True)
    monkeypatch.setattr(
        websearch.httpx,
        "post",
        lambda *args, **kwargs: FakeResponse(
            {
                "results": [
                    {
                        "title": "  Garansi   Xiaomi ",
                        "url": "https://example.com/garansi",
                        "content": "Masa garansi resmi 12 bulan.",
                    },
                    {"title": "Tanpa URL", "url": "javascript:alert(1)", "content": "dibuang"},
                ]
            }
        ),
    )

    results = websearch.search("garansi xiaomi")

    assert results == [
        {
            "title": "Garansi Xiaomi",
            "url": "https://example.com/garansi",
            "content": "Masa garansi resmi 12 bulan.",
        }
    ]


def test_clean_url_only_allows_http_and_https():
    assert websearch._clean_url("https://example.com/x") == "https://example.com/x"
    assert websearch._clean_url("http://example.com") == "http://example.com"
    assert websearch._clean_url("javascript:alert(1)") == ""
    assert websearch._clean_url("") == ""
