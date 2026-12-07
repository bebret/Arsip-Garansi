"""Kirim >=100 request campuran supaya grafik Grafana terisi saat demo."""

import os
import random
import sys
import time

import httpx

BASE_URL = os.environ.get("BASE_URL", "http://app:8000")
EMAIL = os.environ.get("SEED_EMAIL", "alice@example.com")
PASSWORD = os.environ.get("SEED_PASSWORD", "")
DURATION_SECONDS = int(os.environ.get("LOAD_TEST_SECONDS", "90"))
TOTAL_REQUESTS = int(os.environ.get("LOAD_TEST_REQUESTS", "160"))

QUESTIONS = [
    "garansi apa yang masih aktif bulan ini?",
    "kalau layar retak ditanggung nggak?",
    "syarat klaim apa saja?",
    "barang apa yang garansinya segera habis?",
    "apakah kerusakan engsel ditanggung?",
]


def login(client: httpx.Client) -> None:
    response = client.post(
        f"{BASE_URL}/api/auth/login", json={"email": EMAIL, "password": PASSWORD}
    )
    if response.status_code != 200:
        print(f"login gagal ({response.status_code}): {response.text}", file=sys.stderr)
        raise SystemExit(1)
    client.headers["Authorization"] = f"Bearer {response.json()['access_token']}"


def main() -> int:
    if not PASSWORD:
        print("SEED_PASSWORD belum diisi; load test butuh akun seed.", file=sys.stderr)
        return 1

    with httpx.Client(timeout=60.0) as client:
        login(client)
        start = time.monotonic()
        interval = DURATION_SECONDS / TOTAL_REQUESTS
        counts: dict[str, int] = {}
        for index in range(TOTAL_REQUESTS):
            target = index % 4
            if target == 0:
                label, response = "healthz", client.get(f"{BASE_URL}/healthz")
            elif target in (1, 2):
                label = "items"
                response = client.get(f"{BASE_URL}/api/items")
            else:
                label = "ask"
                response = client.post(
                    f"{BASE_URL}/api/ask", json={"question": random.choice(QUESTIONS)}
                )
            counts[label] = counts.get(label, 0) + 1
            print(f"{index + 1:3d}/{TOTAL_REQUESTS} {label:8s} -> {response.status_code}")
            elapsed = time.monotonic() - start
            target_time = (index + 1) * interval
            if target_time > elapsed:
                time.sleep(target_time - elapsed)

    print("selesai:", counts)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
