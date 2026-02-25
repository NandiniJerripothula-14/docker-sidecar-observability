import json
import os
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(os.getenv("PORT", "8080"))
logs_buffer = deque(maxlen=10)
REQUIRED_FIELDS = {"level", "message", "timestamp", "service_name", "environment"}


class Handler(BaseHTTPRequestHandler):
    def _send_json(self, status_code: int, payload):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/health":
            self._send_json(200, {"status": "ok", "stored_logs": len(logs_buffer)})
            return

        if self.path == "/logs":
            self._send_json(200, list(logs_buffer))
            return

        self._send_json(404, {"error": "not found"})

    def do_POST(self):
        if self.path != "/logs":
            self._send_json(404, {"error": "not found"})
            return

        try:
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length)
            payload = json.loads(raw.decode("utf-8"))

            if not isinstance(payload, dict):
                raise ValueError("Payload must be a JSON object")

            missing = REQUIRED_FIELDS - set(payload.keys())
            if missing:
                raise ValueError(f"Missing required fields: {', '.join(sorted(missing))}")

            for field in REQUIRED_FIELDS:
                if not isinstance(payload[field], str):
                    raise ValueError(f"Field '{field}' must be a string")

            logs_buffer.append(payload)
            print(json.dumps(payload), flush=True)
            self._send_json(202, {"status": "accepted"})
        except Exception as exc:
            self._send_json(400, {"error": str(exc)})

    def log_message(self, format, *args):
        return


if __name__ == "__main__":
    server = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    server.serve_forever()
