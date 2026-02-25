import json
import os
import threading
import time
import urllib.request
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

SERVICE_NAME = os.getenv("SERVICE_NAME", "unknown-service")
ENVIRONMENT = os.getenv("ENVIRONMENT", "development")
LOG_FILE_PATH = os.getenv("LOG_FILE_PATH", "/var/log/app/app.log")
LOG_AGGREGATOR_URL = os.getenv("LOG_AGGREGATOR_URL", "http://log-aggregator:8080/logs")
HEALTH_PORT = int(os.getenv("HEALTH_PORT", "9200"))

state = {
    "forwarded": 0,
    "last_forwarded_at": None,
    "last_error": None,
}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def post_log(payload: dict) -> None:
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        LOG_AGGREGATOR_URL,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=5) as resp:
        if resp.status != 202:
            raise RuntimeError(f"Unexpected response status: {resp.status}")


def run_forwarder() -> None:
    while not os.path.exists(LOG_FILE_PATH):
        time.sleep(1)

    with open(LOG_FILE_PATH, "r", encoding="utf-8") as source:
        source.seek(0, os.SEEK_SET)
        while True:
            line = source.readline()
            if not line:
                time.sleep(0.5)
                continue

            text = line.strip()
            if not text:
                continue

            try:
                parsed = json.loads(text)
                if not isinstance(parsed, dict):
                    continue

                parsed["service_name"] = SERVICE_NAME
                parsed["environment"] = ENVIRONMENT
                post_log(parsed)
                state["forwarded"] += 1
                state["last_forwarded_at"] = utc_now()
                state["last_error"] = None
            except Exception as exc:
                state["last_error"] = str(exc)


class Handler(BaseHTTPRequestHandler):
    def _send_json(self, status_code: int, payload: dict):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/health":
            self._send_json(
                200,
                {
                    "status": "ok",
                    "service_name": SERVICE_NAME,
                    "environment": ENVIRONMENT,
                    "forwarded": state["forwarded"],
                    "last_forwarded_at": state["last_forwarded_at"],
                    "last_error": state["last_error"],
                },
            )
            return

        self._send_json(404, {"error": "not found"})

    def log_message(self, format, *args):
        return


if __name__ == "__main__":
    thread = threading.Thread(target=run_forwarder, daemon=True)
    thread.start()

    server = ThreadingHTTPServer(("0.0.0.0", HEALTH_PORT), Handler)
    server.serve_forever()
