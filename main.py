"""Biddut Meter — entry point.

Default view is the medium-size Dashboard with prominent budget input.
Hit 'Shrink to overlay' to switch to the tiny floating widget. Hit the
'...' button on the overlay (or use the tray) to come back.
"""
from __future__ import annotations

import sys
import warnings
warnings.filterwarnings("ignore", category=FutureWarning)

import threading
import time

from tracker import AppConfig, DataStore, Tracker
from power import PowerMeter
from gui import Dashboard, _fmt_tk
from mini import MiniWidget
from tray import TrayIcon
from branding import APP_NAME
from wizard import SetupWizard, needs_setup
import notifier


def main() -> None:
    config = AppConfig.load()
    data = DataStore.load()
    meter = PowerMeter(psu_efficiency=config.psu_efficiency)

    def _catch_up_notice(hours: float, kwh: float, tk: float) -> None:
        # Skip the toast for tiny catch-ups (under 2 minutes)
        if hours * 60 < 2:
            return
        notifier.notify(
            f"{APP_NAME} — pre-existing uptime added",
            f"Found {hours:.1f} h of PC uptime before tracking started. "
            f"Added ~Tk {tk:.2f} ({kwh:.3f} kWh) to today's total at current power.")

    tracker = Tracker(
        meter=meter,
        config=config,
        data=data,
        on_budget_breach=lambda cost, budget: notifier.budget_breach(cost, budget),
        on_catch_up=_catch_up_notice,
    )
    tracker.start()

    state = {"quitting": False,
             "tray": None,
             "dashboard": None,
             "mini": None,
             "mode": "dashboard"}        # 'dashboard' or 'overlay'

    # --- Build (lazily) the dashboard ---------------------------------------

    def get_dashboard() -> Dashboard:
        d = state["dashboard"]
        if d is None or not d.winfo_exists():
            d = Dashboard(tracker=tracker, config=config, data=data,
                          on_shrink=switch_to_overlay)
            state["dashboard"] = d
            # Close button -> hide to tray, don't quit
            d.protocol("WM_DELETE_WINDOW", d.withdraw)
        return d

    # --- Build (lazily) the mini widget -------------------------------------

    def get_mini() -> MiniWidget:
        m = state["mini"]
        if m is None or not m.winfo_exists():
            m = MiniWidget(tracker=tracker, config=config, data=data,
                           on_open_details=switch_to_dashboard,
                           on_quit=quit_app)
            state["mini"] = m
            # Close button on mini -> hide to tray
            m.protocol("WM_DELETE_WINDOW", m.withdraw)
        return m

    # --- Switchers ----------------------------------------------------------

    def switch_to_overlay():
        d = state["dashboard"]
        if d and d.winfo_exists():
            d.withdraw()
        m = get_mini()
        m.deiconify()
        m.lift()
        m.attributes("-topmost", True)
        state["mode"] = "overlay"

    def switch_to_dashboard():
        m = state["mini"]
        if m and m.winfo_exists():
            m.withdraw()
        d = get_dashboard()
        d.deiconify()
        d.lift()
        d.focus_force()
        state["mode"] = "dashboard"

    # --- Quit ---------------------------------------------------------------

    def quit_app():
        if state["quitting"]:
            return
        state["quitting"] = True
        # Use whichever window is alive to schedule the actual shutdown
        target = None
        for w in (state["dashboard"], state["mini"]):
            if w is not None and w.winfo_exists():
                target = w
                break
        if target is not None:
            target.after(0, _do_quit)
        else:
            _do_quit()

    def _do_quit():
        try:
            if state["tray"]:
                state["tray"].stop()
        except Exception:
            pass
        tracker.stop()
        for w in (state["dashboard"], state["mini"]):
            try:
                if w is not None and w.winfo_exists():
                    w.destroy()
            except Exception:
                pass

    # --- Tray ---------------------------------------------------------------

    def tray_show():
        # Show whatever was the active mode
        if state["mode"] == "overlay":
            switch_to_overlay()
        else:
            switch_to_dashboard()

    tray = TrayIcon(on_show=tray_show, on_quit=quit_app, title=APP_NAME)
    state["tray"] = tray
    tray.run_in_background()

    def update_tray_title():
        while not state["quitting"]:
            snap = tracker.last_snapshot()
            if snap and tray.icon is not None:
                tray.update_title(
                    f"{APP_NAME} — {snap.total_watts:.0f} W  ·  "
                    f"This month: {_fmt_tk(tracker.month_cost_tk())}")
            time.sleep(3)

    threading.Thread(target=update_tray_title, daemon=True).start()

    # --- Launch -------------------------------------------------------------

    dash = get_dashboard()

    if sys.platform == "darwin":
        # No tray on macOS: the Dock icon brings a closed window back
        dash.createcommand("tk::mac::ReopenApplication", tray_show)
        dash.createcommand("tk::mac::Quit", quit_app)

    # First-run wizard — modal on top of the dashboard, blocks until done
    if needs_setup(config):
        dash.withdraw()  # hide while wizard is up

        def after_wizard(cfg: AppConfig) -> None:
            # Apply any settings changed by the wizard
            meter.set_psu_efficiency(cfg.psu_efficiency)
            # Refresh inline controls in the dashboard if it has them
            try:
                dash.inline_budget_var.set(str(int(cfg.budget_tk_monthly)))
                dash.inline_rate_var.set(f"{cfg.tariff.flat_rate:.2f}")
                # The Settings tab too, or its Save would undo the wizard
                dash.budget_var.set(str(cfg.budget_tk_monthly))
                dash.rate_var.set(f"{cfg.tariff.flat_rate:.2f}")
                dash.connection_var.set(cfg.tariff.connection)
            except Exception:
                pass
            dash.deiconify()
            dash.lift()

        # Build a temporary hidden root so the Toplevel-style wizard works
        # if the dashboard is hidden — actually Dashboard is a CTk root so
        # we can use it directly as the master.
        SetupWizard(master=dash, config=config, on_finish=after_wizard)

    try:
        dash.mainloop()
    finally:
        tracker.stop()


if __name__ == "__main__":
    main()
