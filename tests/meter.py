"""Checks the house meter: reading, storing and pricing. No window needed."""
import json
import os
import sys
import tempfile
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

os.environ["HOME"] = os.environ["LOCALAPPDATA"] = tempfile.mkdtemp()
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import meter
from electricity import TariffConfig, cost_for_pc

assert meter.normalise_address("  http://192.168.0.5/ ") == "192.168.0.5"
assert meter.normalise_address("") == ""


def raw(kwh, peak=1.0):
    return json.dumps({"v": 220, "a": 3, "w": 640, "total_kwh": 100,
                       "days": {"2026-12-27": {"kwh": kwh, "peak_kwh": peak}}}).encode()


for bad in (b"<html>", b"{}", b"[]", raw("x"), raw(-1), raw(float("nan"))):
    try:
        meter.parse_reading(bad)
    except ValueError:
        pass
    else:
        raise AssertionError(bad)

path = Path(tempfile.mkdtemp()) / "meter.json"
store = meter.MeterStore.load(path)
store.merge(meter.parse_reading(raw(4.0)))
store.merge(meter.parse_reading(raw(2.0, 0.5)))
store.save()
assert meter.MeterStore.load(path).kwh("2026-12") == (4.0, 1.0)
assert store.kwh("2027-01") == (0.0, 0.0)

tiered = TariffConfig(mode="tiered", baseline_household_kwh=250)
assert cost_for_pc(100, TariffConfig(mode="tiered", baseline_household_kwh=0)) \
    == meter.cost(100, 0, tiered)
assert meter.cost(10, 0, TariffConfig(mode="flat", flat_rate=8.0)) == 80.0
tou = TariffConfig(connection="commercial-tou")
assert round(meter.cost(10, 4, tou), 2) == round((4 * 18.43 + 6 * 13.82) * 1.05, 2)

path.write_text("{not json", encoding="utf-8")
assert meter.MeterStore.load(path).days == {}

client = meter.MeterClient(store)
store.address = "127.0.0.1:1"
before = dict(store.days)
client.poll_once()
assert client.live is None and client.error and store.days == before

import threading
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
from fake_meter import make_server

server = make_server(0)
threading.Thread(target=server.serve_forever, daemon=True).start()
store.address = f"127.0.0.1:{server.server_port}"
saved = path.read_text(encoding="utf-8")
client.poll_once()
assert client.live.w > 0 and not client.error
# Made-up units are shown but never join the house's own totals.
assert client.view.kwh("")[0] > 0
assert store.days == before and path.read_text(encoding="utf-8") == saved
server.shutdown()


class Silent(BaseHTTPRequestHandler):
    """The device when its PZEM does not answer."""
    def do_GET(self):
        self.send_error(503)

    def log_message(self, *args):
        pass


server = HTTPServer(("127.0.0.1", 0), Silent)
threading.Thread(target=server.serve_forever, daemon=True).start()
store.address = f"127.0.0.1:{server.server_port}"
client.poll_once()
assert client.live is None and client.sensor_fault and client.view is store
server.shutdown()
store.address = "127.0.0.1:1"
client.poll_once()
assert client.error and not client.sensor_fault

print("meter ok")
