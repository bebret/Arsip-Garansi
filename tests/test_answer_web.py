import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

import ai.answer as answer  # noqa: E402
from ai import websearch  # noqa: E402

WEB_RESULT = {
    "title": "Garansi Xiaomi",
    "url": "https://example.com/garansi",
    "content": "Garansi resmi 12 bulan untuk baterai.",
}


def _patch_web(monkeypatch, results):
    monkeypatch.setattr(websearch, "enabled", lambda: True)
    monkeypatch.setattr(websearch, "search", lambda query, limit=None: list(results))
    monkeypatch.setattr(answer, "_call_llm", lambda *args, **kwargs: None)


def test_web_fallback_when_archive_empty(monkeypatch):
    _patch_web(monkeypatch, [WEB_RESULT])

    text, mode, results = answer.compose_answer("ketentuan garansi resmi Xiaomi", [], [])

    assert mode == "web_template"
    assert "https://example.com/garansi" in text
    assert results == [WEB_RESULT]


def test_no_web_results_means_refusal(monkeypatch):
    _patch_web(monkeypatch, [])

    text, mode, results = answer.compose_answer("ketentuan garansi resmi Xiaomi", [], [])

    assert mode == "refused_no_data"
    assert results == []


def test_llm_admitting_missing_terms_triggers_web(monkeypatch):
    monkeypatch.setattr(websearch, "enabled", lambda: True)
    monkeypatch.setattr(websearch, "search", lambda query, limit=None: [WEB_RESULT])
    # Jawaban lokal mengaku syaratnya tidak ada; panggilan kedua (web) -> None.
    answers = iter(
        ["Detail syarat garansi tidak tersedia di konteks. Yang ada hanya label barangnya."]
    )
    monkeypatch.setattr(answer, "_call_llm", lambda *args, **kwargs: next(answers, None))

    chunks = [
        {
            "item_id": "x",
            "name": "Laptop ASUS TUF A15",
            "chunk_index": 0,
            "content": "Laptop ASUS TUF A15 Asus",
            "distance": 0.2,
        }
    ]

    text, mode, results = answer.compose_answer("syarat garansi laptop asus tuf a15", [], chunks)

    assert mode == "web_template"
    assert results == [WEB_RESULT]


def test_local_status_answer_does_not_hit_web(monkeypatch):
    calls = []
    monkeypatch.setattr(websearch, "enabled", lambda: True)
    monkeypatch.setattr(websearch, "search", lambda query, limit=None: calls.append(query) or [])
    monkeypatch.setattr(answer, "_call_llm", lambda *args, **kwargs: None)

    items = [
        {
            "name": "Laptop",
            "brand": None,
            "status": "aktif",
            "end_date": date(2028, 1, 1),
            "days_left": 500,
        }
    ]
    text, mode, results = answer.compose_answer("kapan garansi laptop habis?", items, [])

    assert mode == "template"
    assert calls == []
    assert results == []
