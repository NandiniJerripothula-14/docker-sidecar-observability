import os
import re
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

SERVICE_NAME = os.getenv("SERVICE_NAME", "unknown-service")
ENVIRONMENT = os.getenv("ENVIRONMENT", "development")
APP_METRICS_URL = os.getenv("APP_METRICS_URL", "http://user-service:3001/metrics")
SCRAPE_INTERVAL_SECONDS = int(os.getenv("SCRAPE_INTERVAL_SECONDS", "15"))
PORT = int(os.getenv("PORT", "9100"))

metrics_lock = threading.Lock()
latest_metrics = ""
last_error = None

metric_line_pattern = re.compile(r"^([a-zA-Z_:][a-zA-Z0-9_:]*)(\{[^}]*\})?\s+(.+)$")


def enrich_metric_line(line: str) -> str:
    match = metric_line_pattern.match(line)
    if not match:
        return line

    name, labels_block, value_part = match.groups()
    sidecar_labels = f'service_name="{SERVICE_NAME}",environment="{ENVIRONMENT}"'

    if labels_block:
        labels_content = labels_block[1:-1].strip()
        if labels_content:
            new_labels = "{" + labels_content + "," + sidecar_labels + "}"
        else:
            new_labels = "{" + sidecar_labels + "}"
    else:
        new_labels = "{" + sidecar_labels + "}"

    return f"{name}{new_labels} {value_part}"


def enrich_metrics(raw_text: str) -> str:
    enriched = []
    for line in raw_text.splitlines():
        if not line:
            continue
        if line.startswith("#"):
            enriched.append(line)
            continue
        enriched.append(enrich_metric_line(line))
    return "\n".join(enriched) + "\n"


def scrape_once() -> None:
    global latest_metrics, last_error
    try:
        with urllib.request.urlopen(APP_METRICS_URL, timeout=5) as response:
            payload = response.read().decode("utf-8")
        transformed = enrich_metrics(payload)
        with metrics_lock:
            latest_metrics = transformed
            last_error = None
    except Exception as exc:
        with metrics_lock:
            last_error = str(exc)


def run_scraper() -> None:
    while True:
        scrape_once()
        time.sleep(SCRAPE_INTERVAL_SECONDS)


class Handler(BaseHTTPRequestHandler):
    def _send_text(self, status_code: int, body: str, content_type: str = "text/plain"):
        body_bytes = body.encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body_bytes)))
        self.end_headers()
        self.wfile.write(body_bytes)

    def do_GET(self):
        if self.path == "/health":
            with metrics_lock:
                error = last_error
            if error:
                self._send_text(503, f"error: {error}\n")
            else:
                self._send_text(200, "ok\n")
            return

        if self.path == "/metrics":
            with metrics_lock:
                body = latest_metrics
            self._send_text(200, body or "", "text/plain")
            return

        self._send_text(404, "not found\n")

    def log_message(self, format, *args):
        return


if __name__ == "__main__":
    thread = threading.Thread(target=run_scraper, daemon=True)
    thread.start()

    server = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    server.serve_forever()
