"""A pretend house meter, for trying the app without the hardware.

    python tools/fake_meter.py      then enter 127.0.0.1:8080 on the Meter page
"""
from __future__ import annotations

import json
import random
import time
from datetime import date, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer


def make_server(port: int) -> HTTPServer:
    started = time.time()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path != "/reading":
                self.send_error(404)
                return
            watts = random.uniform(400, 900)
            used = (time.time() - started) * 650 / 3_600_000   # kWh since start
            today = date.today()
            body = json.dumps({
                "fake": True,
                "v": round(random.uniform(215, 228), 1),
                "a": round(watts / 220, 2),
                "w": round(watts),
                "total_kwh": round(123.4 + used, 3),
                "days": {
                    str(today - timedelta(days=1)): {"kwh": 7.8, "peak_kwh": 2.1},
                    str(today): {"kwh": round(3.2 + used, 3), "peak_kwh": 0.9},
                },
            }).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    return HTTPServer(("127.0.0.1", port), Handler)


if __name__ == "__main__":
    print("Fake meter on http://127.0.0.1:8080/reading  (Ctrl+C to stop)")
    make_server(8080).serve_forever()
