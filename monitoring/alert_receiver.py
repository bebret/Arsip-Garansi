"""Penerima webhook alert Grafana untuk demo: cetak payload ke stdout.

Dipakai contact point `alert-webhook` di provisioning Grafana. Lihat log dengan:
    docker compose logs -f alert_receiver
"""

import json
from http.server import BaseHTTPRequestHandler, HTTPServer


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):  # health check sederhana
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"ok")

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length)
        try:
            payload = json.loads(body)
            status = payload.get("status")
            alerts = payload.get("alerts", [])
            names = [
                alert.get("labels", {}).get("alertname")
                for alert in alerts
                if isinstance(alert, dict)
            ]
            print(f"[alert] status={status} alerts={names}", flush=True)
        except (ValueError, TypeError):
            print("[alert] payload:", body[:500], flush=True)
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"ok")

    def log_message(self, *args):  # jangan spam log akses
        return


if __name__ == "__main__":
    HTTPServer(("0.0.0.0", 8080), Handler).serve_forever()
