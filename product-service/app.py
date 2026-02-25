import json
import os
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Lock

SERVICE_NAME = os.getenv("SERVICE_NAME", "product-service")
PORT = int(os.getenv("PORT", "3002"))
LOG_FILE_PATH = os.getenv("LOG_FILE_PATH", "/var/log/app/app.log")

request_counts = {}
request_counts_lock = Lock()


def ensure_log_file_ready() -> None:
    os.makedirs(os.path.dirname(LOG_FILE_PATH), exist_ok=True)
    with open(LOG_FILE_PATH, "a", encoding="utf-8"):
        pass


def write_log(level: str, message: str) -> None:
    entry = {
        "level": level,
        "message": message,
        "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
    }
    with open(LOG_FILE_PATH, "a", encoding="utf-8") as log_file:
        log_file.write(json.dumps(entry) + "\n")


def increment_request_count(method: str, path: str) -> None:
    with request_counts_lock:
        key = (method, path)
        request_counts[key] = request_counts.get(key, 0) + 1


def build_metrics_body() -> str:
    lines = [
        "# HELP app_http_requests_total The total number of HTTP requests received.",
        "# TYPE app_http_requests_total counter",
    ]
    with request_counts_lock:
        for (method, path), count in sorted(request_counts.items()):
            lines.append(
                f'app_http_requests_total{{method="{method}",path="{path}"}} {count}'
            )
    if len(lines) == 2:
        lines.append('app_http_requests_total{method="NONE",path="NONE"} 0')
    return "\n".join(lines) + "\n"


class Handler(BaseHTTPRequestHandler):
    def _send_json(self, status_code: int, payload: dict) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_text(self, status_code: int, body: str, content_type: str = "text/plain") -> None:
        body_bytes = body.encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body_bytes)))
        self.end_headers()
        self.wfile.write(body_bytes)

    def do_GET(self):
        increment_request_count("GET", self.path)
        write_log("info", f"GET {self.path}")

        if self.path == "/health":
            self._send_json(200, {"status": "ok", "service": SERVICE_NAME})
            return

        if self.path == "/metrics":
            metrics = build_metrics_body()
            self._send_text(200, metrics, "text/plain")
            return

        self._send_json(200, {"service": SERVICE_NAME, "message": "Hello from service"})

    def log_message(self, format, *args):
        return


if __name__ == "__main__":
    ensure_log_file_ready()
    write_log("info", f"{SERVICE_NAME} started on port {PORT}")
    server = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    server.serve_forever()
