"""Riwayat percakapan singkat, disimpan per user di cookie (tanpa tabel baru)."""

import json
from dataclasses import dataclass, field
from urllib.parse import quote, unquote

MAX_TURNS = 12
MAX_SOURCES = 3
MAX_SOURCE_CHARS = 160
MAX_TEXT = 1200
# Browser (dan .NET) menolak cookie di atas 4096 byte; sisakan ruang untuk header lain.
MAX_COOKIE_BYTES = 3800

COOKIE_NAME = "ask_history"


@dataclass
class Turn:
    role: str  # "user" | "assistant"
    text: str
    mode: str = ""
    sources: list[dict] = field(default_factory=list)


def _source_payload(chunk: dict) -> dict:
    """Hanya field JSON-safe yang disimpan di cookie."""
    snippet = str(chunk.get("content") or chunk.get("snippet") or "")
    payload = {
        "name": str(chunk.get("name") or "")[:80],
        "content": snippet[:MAX_SOURCE_CHARS],
    }
    url = str(chunk.get("url") or "")[:300]
    if url:
        payload["url"] = url
    return payload


def make_sources(chunks: list[dict]) -> list[dict]:
    return [_source_payload(chunk) for chunk in chunks[:MAX_SOURCES]]


def make_web_sources(results: list[dict]) -> list[dict]:
    """Sumber web: judul + potongan + URL, dipakai di halaman /ask."""
    return [
        _source_payload(
            {"name": result.get("title"), "content": result.get("content"), "url": result.get("url")}
        )
        for result in results[:MAX_SOURCES]
    ]


def load(raw: str | None) -> list[Turn]:
    if not raw:
        return []
    try:
        data = json.loads(unquote(raw))
    except (ValueError, TypeError):
        return []
    if not isinstance(data, list):
        return []
    turns: list[Turn] = []
    for item in data[-MAX_TURNS:]:
        if not isinstance(item, dict):
            continue
        role = item.get("role")
        text = item.get("text")
        if role not in ("user", "assistant") or not isinstance(text, str):
            continue
        sources = item.get("sources") or []
        turns.append(
            Turn(
                role=role,
                text=text[:MAX_TEXT],
                mode=str(item.get("mode") or ""),
                sources=[s for s in sources if isinstance(s, dict)][:MAX_SOURCES],
            )
        )
    return turns


def _encode(payload: list[dict]) -> str:
    return quote(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), safe="")


def _turn_payload(turn: Turn) -> dict:
    return {
        "role": turn.role,
        "text": turn.text[:MAX_TEXT],
        "mode": turn.mode,
        "sources": turn.sources[:MAX_SOURCES],
    }


def dump(turns: list[Turn]) -> str:
    # Header cookie hanya latin-1; jawaban LLM bisa memuat em dash.
    # Buang giliran terlama sampai muat di batas cookie browser.
    payload: list[dict] = []
    for turn in reversed(turns[-MAX_TURNS:]):
        payload.insert(0, _turn_payload(turn))
        if len(_encode(payload)) > MAX_COOKIE_BYTES:
            payload.pop(0)
            break

    # Satu giliran saja tetap bisa kepanjangan: pangkas teks + sumbernya.
    if not payload and turns:
        entry = _turn_payload(turns[-1])
        entry["sources"] = []
        while entry["text"] and len(_encode([entry])) > MAX_COOKIE_BYTES:
            entry["text"] = entry["text"][: len(entry["text"]) // 2]
        payload = [entry]

    return _encode(payload)
