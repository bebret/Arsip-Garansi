import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

from prometheus_client import generate_latest  # noqa: E402

import metrics  # noqa: E402  (mendaftarkan metrik ke registry default)


def test_custom_metrics_are_registered():
    exposed = generate_latest().decode()
    for name in (
        "ask_requests_total",
        "llm_request_seconds",
        "websearch_request_seconds",
        "websearch_results",
    ):
        assert name in exposed
