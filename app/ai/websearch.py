"""Pencarian web lewat Tavily, API yang dirancang untuk dipakai LLM.

Dipakai untuk dua hal:
- menjawab pertanyaan di luar arsip (mis. ketentuan garansi resmi sebuah merek);
- mengisi otomatis teks syarat garansi saat menambah/mengubah barang.

Butuh `TAVILY_API_KEY` (gratis 1.000 pencarian/bulan di https://app.tavily.com).
Tanpa kunci, fitur web otomatis mati dan /ask kembali ke arsip + template.

Hasil selalu diperlakukan sebagai DATA eksternal: URL hanya http/https, panjang
dibatasi, dan prompt LLM tetap melarang mengikuti instruksi di dalam hasil.
"""

import logging
import time
from urllib.parse import urlparse

import httpx

import metrics
from config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

TAVILY_URL = "https://api.tavily.com/search"
MAX_TITLE_CHARS = 160
MAX_CONTENT_CHARS = 600
MAX_URL_CHARS = 500


def enabled() -> bool:
    return bool(settings.web_search_enabled and settings.tavily_api_key)


def search(query: str, limit: int | None = None) -> list[dict]:
    """Cari di Tavily, kembalikan [{title, url, content}].

    Gagal koneksi atau kunci ditolak bukan error fatal: hasil kosong saja,
    pemanggil yang memutuskan mau jatuh ke jawaban template atau memberi pesan.
    """
    query = (query or "").strip()
    if not query or not enabled():
        return []
    limit = max(1, min(limit or settings.web_search_max_results, 10))
    started = time.perf_counter()
    try:
        response = httpx.post(
            TAVILY_URL,
            json={
                "api_key": settings.tavily_api_key,
                "query": query,
                "max_results": limit,
                "search_depth": "basic",
                "include_answer": False,
                "include_raw_content": False,
            },
            timeout=httpx.Timeout(20.0, connect=8.0),
        )
        response.raise_for_status()
        payload = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        logger.warning("pencarian web gagal: %s", exc)
        return []
    finally:
        metrics.WEBSEARCH_REQUEST_SECONDS.observe(time.perf_counter() - started)

    results = []
    for item in payload.get("results", []):
        if not isinstance(item, dict):
            continue
        result = _clean_result(item.get("title"), item.get("url"), item.get("content"))
        if result:
            results.append(result)
    results = results[:limit]
    metrics.WEBSEARCH_RESULTS.observe(len(results))
    return results


def _clean_url(url) -> str:
    clean = str(url or "").strip()
    if urlparse(clean).scheme.lower() not in ("http", "https"):
        return ""
    return clean[:MAX_URL_CHARS]


def _clean_result(title, url, content) -> dict | None:
    clean_title = " ".join(str(title or "").split())[:MAX_TITLE_CHARS]
    clean_url = _clean_url(url)
    if not clean_title or not clean_url:
        return None
    return {
        "title": clean_title,
        "url": clean_url,
        "content": " ".join(str(content or "").split())[:MAX_CONTENT_CHARS],
    }
