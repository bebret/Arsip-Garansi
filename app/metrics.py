"""Metrik Prometheus kustom untuk pipeline AI dan pencarian web.

Ikut diekspos di /metrics karena memakai registry default yang sama dengan
prometheus-fastapi-instrumentator.
"""

from prometheus_client import Counter, Histogram

ASK_REQUESTS = Counter(
    "ask_requests_total",
    "Jumlah pertanyaan /ask menurut mode jawaban.",
    ["mode"],
)

LLM_REQUEST_SECONDS = Histogram(
    "llm_request_seconds",
    "Durasi panggilan LLM dalam detik.",
    buckets=(0.1, 0.25, 0.5, 1, 2, 5, 10, 20, 45, 90),
)

WEBSEARCH_REQUEST_SECONDS = Histogram(
    "websearch_request_seconds",
    "Durasi pencarian web Tavily dalam detik.",
    buckets=(0.05, 0.1, 0.25, 0.5, 1, 2, 5, 10, 20),
)

WEBSEARCH_RESULTS = Histogram(
    "websearch_results",
    "Jumlah hasil yang dikembalikan satu pencarian web.",
    buckets=(0, 1, 2, 3, 5, 8, 10),
)
