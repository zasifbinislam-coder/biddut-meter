"""Opens the real windows on Windows and walks the tariff settings."""
import os
import sys
import tempfile
from pathlib import Path

os.environ["LOCALAPPDATA"] = tempfile.mkdtemp()
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from electricity import DEFAULT_RATE_BY_CONNECTION
from gui import Dashboard
from power import PowerMeter
from tracker import AppConfig, DataStore, Tracker
from wizard import SetupWizard

config, data = AppConfig.load(), DataStore.load()
tracker = Tracker(PowerMeter(), config, data)
dash = Dashboard(tracker=tracker, config=config, data=data)
errors = []
dash.report_callback_exception = lambda *exc: errors.append(exc)

wizard = SetupWizard(master=dash, config=config, on_finish=lambda cfg: None)
wizard.update()
need, have = wizard.winfo_reqheight(), wizard.winfo_height()
print(f"::notice::setup window needs {need}px, has {have}px")
assert need <= have, "setup window is cut off"
wizard.connection_var.set("commercial-tou")
wizard.rate_var.set(f"{DEFAULT_RATE_BY_CONNECTION['commercial-tou']:.2f}")
wizard._on_finish()
dash._show_page("meter")
dash.update()
assert AppConfig.load().tariff.connection == "commercial-tou"

dash.connection_var.set("commercial")
dash.rate_var.set("16.13")
dash._save_settings()
assert AppConfig.load().tariff.connection == "commercial"
assert dash.inline_rate_var.get() == "16.13"

data.daily["2026-12-01"] = {"runtime_s": 3600.0, "kwh": 1.0}
for page in ("pc", "house", "components", "history", "settings"):
    dash._show_page(page)
    dash.update()
dash._refresh()
dash.update()
assert not errors, errors
dash.destroy()
print("smoke test passed")
