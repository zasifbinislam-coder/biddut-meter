"""CustomTkinter dashboard for the Biddut monitor."""
from __future__ import annotations

import warnings
warnings.filterwarnings("ignore", category=FutureWarning, module="power")

import sys
import tkinter as tk
from typing import List

import customtkinter as ctk

from tracker import AppConfig, DataStore, Tracker
from electricity import DEFAULT_RATE_BY_CONNECTION, cost_for_pc, day_peak_kwh
from branding import apply_window_icon as _apply_window_icon
from house import HouseConfig
from house_tab import HouseTab
from meter import MeterClient, MeterStore
from meter_tab import MeterTab


ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("dark-blue")


def _fmt_duration(seconds: float) -> str:
    s = int(max(0, seconds))
    d, s = divmod(s, 86400)
    h, s = divmod(s, 3600)
    m, s = divmod(s, 60)
    parts = []
    if d: parts.append(f"{d}d")
    if h or d: parts.append(f"{h}h")
    parts.append(f"{m}m")
    parts.append(f"{s}s")
    return " ".join(parts)


def _fmt_tk(amount: float) -> str:
    return f"Tk {amount:,.2f}"


class StatCard(ctk.CTkFrame):
    def __init__(self, master, label: str, value: str = "—", subtitle: str = "", **kw):
        super().__init__(master, corner_radius=12, **kw)
        self.label = ctk.CTkLabel(self, text=label, font=("Segoe UI", 12),
                                  text_color="#9aa7b5")
        self.label.pack(anchor="w", padx=14, pady=(10, 0))
        self.value = ctk.CTkLabel(self, text=value, font=("Segoe UI", 24, "bold"))
        self.value.pack(anchor="w", padx=14)
        self.subtitle = ctk.CTkLabel(self, text=subtitle, font=("Segoe UI", 11),
                                     text_color="#7d8a98")
        self.subtitle.pack(anchor="w", padx=14, pady=(0, 10))

    def update(self, value: str, subtitle: str = ""):
        self.value.configure(text=value)
        if subtitle:
            self.subtitle.configure(text=subtitle)


class HistoryChart(ctk.CTkFrame):
    """Simple bar chart of last N days' cost on a tkinter Canvas."""
    def __init__(self, master, days: int = 30, **kw):
        super().__init__(master, corner_radius=12, **kw)
        self.days = days
        title = ctk.CTkLabel(self, text=f"Last {days} days — daily cost (Tk)",
                             font=("Segoe UI", 13, "bold"))
        title.pack(anchor="w", padx=14, pady=(10, 4))
        self.canvas = tk.Canvas(self, height=160, bg="#1d242d",
                                highlightthickness=0)
        self.canvas.pack(fill="x", padx=14, pady=(0, 12))
        self.canvas.bind("<Configure>", lambda e: self._redraw())
        self._values: List[tuple[str, float]] = []

    def set_data(self, values: List[tuple[str, float]]) -> None:
        self._values = values
        self._redraw()

    def _redraw(self) -> None:
        from datetime import date, timedelta
        c = self.canvas
        c.delete("all")
        w = c.winfo_width()
        h = c.winfo_height()
        if w < 50 or h < 30:
            return
        # Build last N days regardless of presence in data
        today = date.today()
        keys = [(today - timedelta(days=i)).isoformat() for i in range(self.days - 1, -1, -1)]
        d = dict(self._values)
        vals = [d.get(k, 0.0) for k in keys]
        if not vals:
            return
        maxv = max(vals) or 1.0
        bar_w = (w - 20) / len(vals)
        for i, v in enumerate(vals):
            x0 = 10 + i * bar_w + 1
            x1 = 10 + (i + 1) * bar_w - 1
            bar_h = (v / maxv) * (h - 30)
            y0 = h - 10 - bar_h
            y1 = h - 10
            color = "#1f6feb" if v < maxv * 0.66 else ("#d29922" if v < maxv * 0.9 else "#da3633")
            c.create_rectangle(x0, y0, x1, y1, fill=color, outline="")
        # Min/max labels
        c.create_text(8, 6, anchor="nw", text=f"max {maxv:.2f}",
                      fill="#7d8a98", font=("Segoe UI", 9))


class Dashboard(ctk.CTk):
    def __init__(self, tracker: Tracker, config: AppConfig, data: DataStore,
                 on_shrink=None):
        super().__init__()
        self.tracker = tracker
        self.config = config
        self.data = data
        self.on_shrink = on_shrink

        self.title("Biddut Meter")
        self.geometry("1080x720")
        self.minsize(960, 640)
        _apply_window_icon(self)

        self._build_ui()
        self._refresh()

    # --- UI construction ----------------------------------------------------

    def _build_ui(self) -> None:
        # Header --------------------------------------------------------------
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=20, pady=(14, 6))
        ctk.CTkLabel(header, text="Biddut Meter",
                     font=("Segoe UI", 22, "bold")).pack(side="left")
        right_hdr = ctk.CTkFrame(header, fg_color="transparent")
        right_hdr.pack(side="right")
        self.boot_label = ctk.CTkLabel(right_hdr, text="", font=("Segoe UI", 12),
                                       text_color="#9aa7b5")
        self.boot_label.pack(side="right", padx=(8, 0))
        shrink_btn = ctk.CTkButton(
            right_hdr, text="↘  Shrink", width=110, height=28,
            fg_color="#1f3a5f", hover_color="#2a4a7a",
            command=self._shrink)
        shrink_btn.pack(side="right", padx=(0, 12))

        # Main body: sidebar (left) + content area (right) -------------------
        body = ctk.CTkFrame(self, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=14, pady=(0, 8))

        self.sidebar = ctk.CTkFrame(body, width=200, fg_color="#161d28",
                                     corner_radius=12)
        self.sidebar.pack(side="left", fill="y", padx=(6, 0), pady=4)
        self.sidebar.pack_propagate(False)

        # Sidebar header
        ctk.CTkLabel(self.sidebar, text="Sections",
                     font=("Segoe UI", 11, "bold"),
                     text_color="#7d8a98")\
            .pack(anchor="w", padx=14, pady=(14, 4))

        self._nav_buttons: dict = {}
        for key, label in [
            ("pc",         "⚡   PC er biddut"),
            ("house",      "🏠  House er biddut"),
            ("meter",      "🔌  Meter"),
            ("components", "📋  Components"),
            ("history",    "📈  History"),
            ("settings",   "⚙    Settings"),
        ]:
            btn = ctk.CTkButton(
                self.sidebar, text=label, anchor="w",
                width=180, height=38,
                font=("Segoe UI", 12),
                fg_color="transparent", hover_color="#243140",
                text_color="#cbd3da",
                corner_radius=8,
                command=lambda k=key: self._show_page(k))
            btn.pack(fill="x", padx=10, pady=2)
            self._nav_buttons[key] = btn

        # Sidebar status (bottom)
        self.status = ctk.CTkLabel(
            self.sidebar, text="", anchor="w",
            font=("Segoe UI", 9), text_color="#7d8a98",
            wraplength=176, justify="left")
        self.status.pack(side="bottom", fill="x", padx=10, pady=10)

        # Content area
        self.content = ctk.CTkFrame(body, fg_color="transparent")
        self.content.pack(side="left", fill="both", expand=True,
                          padx=(14, 6), pady=4)

        # Build every page (each returns a frame, hidden until selected)
        self.pages: dict = {
            "pc":         self._build_pc_page(),
            "house":      self._build_house_page(),
            "meter":      self._build_meter_page(),
            "components": self._build_components_page(),
            "history":    self._build_history_page(),
            "settings":   self._build_settings_page(),
        }
        self._show_page("pc")

    # --- page switcher ------------------------------------------------------

    def _show_page(self, key: str) -> None:
        # Highlight active nav button
        for k, btn in self._nav_buttons.items():
            if k == key:
                btn.configure(fg_color="#1f3a5f", text_color="#ffffff")
            else:
                btn.configure(fg_color="transparent", text_color="#cbd3da")
        # Swap pages
        for k, page in self.pages.items():
            page.pack_forget()
        self.pages[key].pack(fill="both", expand=True)

    # --- page builders ------------------------------------------------------

    def _build_pc_page(self) -> ctk.CTkFrame:
        page = ctk.CTkFrame(self.content, fg_color="transparent")

        # Live wattage hero
        hero = ctk.CTkFrame(page, corner_radius=14, fg_color="#15273f")
        hero.pack(fill="x", pady=(0, 8))
        left = ctk.CTkFrame(hero, fg_color="transparent")
        left.pack(side="left", padx=20, pady=14)
        ctk.CTkLabel(left, text="Live draw at wall",
                     font=("Segoe UI", 12), text_color="#9aa7b5").pack(anchor="w")
        self.live_watts = ctk.CTkLabel(left, text="— W",
                                       font=("Segoe UI", 44, "bold"),
                                       text_color="#3da6ff")
        self.live_watts.pack(anchor="w")
        self.breakdown = ctk.CTkLabel(left, text="",
                                      font=("Segoe UI", 12),
                                      text_color="#9aa7b5")
        self.breakdown.pack(anchor="w")
        right = ctk.CTkFrame(hero, fg_color="transparent")
        right.pack(side="right", padx=20, pady=14)
        self.util_label = ctk.CTkLabel(right, text="",
                                       font=("Segoe UI", 12),
                                       text_color="#9aa7b5")
        self.util_label.pack(anchor="e")

        # Stats grid (4 cards)
        grid = ctk.CTkFrame(page, fg_color="transparent")
        grid.pack(fill="x", pady=4)
        for i in range(4):
            grid.grid_columnconfigure(i, weight=1, uniform="cards")
        self.session_card = StatCard(grid, "Session", "—", "since app start")
        self.session_card.grid(row=0, column=0, padx=(0, 6), sticky="ew")
        self.today_card = StatCard(grid, "Today", "—", "midnight to now")
        self.today_card.grid(row=0, column=1, padx=6, sticky="ew")
        self.month_card = StatCard(grid, "This Month", "—", "vs limit")
        self.month_card.grid(row=0, column=2, padx=6, sticky="ew")
        self.boot_card = StatCard(grid, "PC Uptime", "—", "since Mac woke" if sys.platform == "darwin" else "since Windows boot")
        self.boot_card.grid(row=0, column=3, padx=(6, 0), sticky="ew")

        # Inline limit + rate + notify
        ctrl = ctk.CTkFrame(page, corner_radius=10, fg_color="#1a2230")
        ctrl.pack(fill="x", pady=(8, 4))
        ctk.CTkLabel(ctrl, text="Monthly limit",
                     font=("Segoe UI", 11), text_color="#9aa7b5")\
            .grid(row=0, column=0, sticky="w", padx=(14, 6), pady=(10, 0))
        self.inline_budget_var = tk.StringVar(value=str(int(self.config.budget_tk_monthly)))
        ctk.CTkEntry(ctrl, textvariable=self.inline_budget_var, width=110,
                     font=("Segoe UI", 14, "bold"))\
            .grid(row=1, column=0, sticky="w", padx=(14, 6), pady=(0, 10))
        ctk.CTkLabel(ctrl, text="Tk / month",
                     font=("Segoe UI", 10), text_color="#7d8a98")\
            .grid(row=1, column=1, sticky="w", pady=(0, 10))

        ctk.CTkLabel(ctrl, text="Electricity rate",
                     font=("Segoe UI", 11), text_color="#9aa7b5")\
            .grid(row=0, column=2, sticky="w", padx=(28, 6), pady=(10, 0))
        self.inline_rate_var = tk.StringVar(value=f"{self.config.tariff.flat_rate:.2f}")
        ctk.CTkEntry(ctrl, textvariable=self.inline_rate_var, width=110,
                     font=("Segoe UI", 14, "bold"))\
            .grid(row=1, column=2, sticky="w", padx=(28, 6), pady=(0, 10))
        ctk.CTkLabel(ctrl, text="Tk / kWh",
                     font=("Segoe UI", 10), text_color="#7d8a98")\
            .grid(row=1, column=3, sticky="w", pady=(0, 10))

        self.inline_notify_var = tk.BooleanVar(value=self.config.notify_on_breach)
        ctk.CTkCheckBox(ctrl, text="Notify when limit cross",
                        variable=self.inline_notify_var,
                        font=("Segoe UI", 11))\
            .grid(row=1, column=4, sticky="w", padx=(28, 6), pady=(0, 10))

        self.inline_save_btn = ctk.CTkButton(
            ctrl, text="Save limit", width=110, height=32,
            command=self._save_inline)
        self.inline_save_btn.grid(row=1, column=5, sticky="e",
                                  padx=(20, 14), pady=(0, 10))
        self.inline_feedback = ctk.CTkLabel(ctrl, text="",
                                            font=("Segoe UI", 11),
                                            text_color="#3fb950")
        self.inline_feedback.grid(row=0, column=5, sticky="e",
                                  padx=(0, 14), pady=(10, 0))

        # Budget progress
        prog_frame = ctk.CTkFrame(page, fg_color="transparent")
        prog_frame.pack(fill="x", pady=(4, 0))
        self.budget_label = ctk.CTkLabel(prog_frame, text="",
                                         font=("Segoe UI", 11),
                                         text_color="#9aa7b5")
        self.budget_label.pack(anchor="w")
        self.budget_bar = ctk.CTkProgressBar(prog_frame, height=12)
        self.budget_bar.pack(fill="x", pady=(2, 0))
        self.budget_bar.set(0)

        return page

    def _build_components_page(self) -> ctk.CTkFrame:
        page = ctk.CTkFrame(self.content, fg_color="transparent")
        ctk.CTkLabel(page, text="Detected components",
                     font=("Segoe UI", 16, "bold"))\
            .pack(anchor="w", padx=4, pady=(4, 6))
        wrap = ctk.CTkScrollableFrame(page, fg_color="transparent")
        wrap.pack(fill="both", expand=True, padx=4)
        headers = ["Type", "Component", "Rated", "Idle", "Detail"]
        widths = [80, 360, 80, 80, 220]
        for col, (h, w) in enumerate(zip(headers, widths)):
            ctk.CTkLabel(wrap, text=h, font=("Segoe UI", 11, "bold"),
                         text_color="#9aa7b5", anchor="w", width=w)\
                .grid(row=0, column=col, padx=6, pady=(4, 8), sticky="w")
        snap = self.tracker.last_snapshot()
        components = snap.components if snap else self.tracker.meter.components
        for r, c in enumerate(components, start=1):
            row = [c.kind.upper(), c.name, f"{c.tdp_watts:.0f} W",
                   f"{c.idle_watts:.1f} W", c.detail]
            for col, val in enumerate(row):
                ctk.CTkLabel(wrap, text=val, font=("Segoe UI", 11),
                             anchor="w", width=widths[col])\
                    .grid(row=r, column=col, padx=6, pady=2, sticky="w")
        total_tdp = sum(c.tdp_watts for c in components)
        total_idle = sum(c.idle_watts for c in components)
        ctk.CTkLabel(
            page,
            text=f"Total rated draw: {total_tdp:.0f} W   ·   Estimated idle: {total_idle:.0f} W",
            font=("Segoe UI", 11), text_color="#9aa7b5")\
            .pack(pady=(8, 4))
        return page

    def _build_house_page(self) -> ctk.CTkFrame:
        page = ctk.CTkFrame(self.content, fg_color="transparent")
        self.house_cfg = HouseConfig.load()
        self.house_tab = HouseTab(
            page,
            house_cfg=self.house_cfg,
            get_rate=lambda: self.config.tariff.flat_rate,
            get_pc_daily_tk=lambda: self.tracker.today_cost_tk(),
        )
        return page

    def _build_meter_page(self) -> ctk.CTkFrame:
        page = ctk.CTkFrame(self.content, fg_color="transparent")
        client = MeterClient(MeterStore.load())
        self.meter_tab = MeterTab(page, client,
                                  get_tariff=lambda: self.config.tariff)
        client.start()
        return page

    def _build_history_page(self) -> ctk.CTkFrame:
        page = ctk.CTkFrame(self.content, fg_color="transparent")
        ctk.CTkLabel(page, text="Daily history",
                     font=("Segoe UI", 16, "bold"))\
            .pack(anchor="w", padx=4, pady=(4, 6))
        self.history_chart = HistoryChart(page, days=30)
        self.history_chart.pack(fill="x", padx=4, pady=(0, 4))
        tbl_wrap = ctk.CTkScrollableFrame(page, fg_color="transparent")
        tbl_wrap.pack(fill="both", expand=True, padx=4, pady=4)
        headers = ["Date", "Runtime", "kWh", "Cost (Tk)"]
        for col, h in enumerate(headers):
            ctk.CTkLabel(tbl_wrap, text=h, font=("Segoe UI", 11, "bold"),
                         text_color="#9aa7b5", anchor="w", width=140)\
                .grid(row=0, column=col, padx=8, pady=(0, 4), sticky="w")
        self._history_table_wrap = tbl_wrap
        return page

    def _build_settings_page(self) -> ctk.CTkFrame:
        page = ctk.CTkFrame(self.content, fg_color="transparent")
        ctk.CTkLabel(page, text="Settings",
                     font=("Segoe UI", 16, "bold"))\
            .pack(anchor="w", padx=4, pady=(4, 6))
        scroll = ctk.CTkScrollableFrame(page, fg_color="transparent")
        scroll.pack(fill="both", expand=True, padx=4)
        self._build_settings_tab(scroll)
        return page

    def _build_settings_tab(self, parent) -> None:
        # --- Primary settings (what most people will touch) -----------------
        primary = ctk.CTkFrame(parent, fg_color="transparent")
        primary.pack(fill="x", padx=12, pady=(12, 4))

        ctk.CTkLabel(primary, text="Monthly budget (Tk)",
                     font=("Segoe UI", 12, "bold")).grid(row=0, column=0,
                                                         sticky="w", pady=(6, 0))
        self.budget_var = tk.StringVar(value=str(self.config.budget_tk_monthly))
        ctk.CTkEntry(primary, textvariable=self.budget_var, width=160)\
            .grid(row=1, column=0, sticky="w", pady=(0, 8))

        ctk.CTkLabel(primary, text="Rate (Tk per kWh)",
                     font=("Segoe UI", 12, "bold")).grid(row=0, column=1,
                                                         sticky="w", padx=(20, 0),
                                                         pady=(6, 0))
        self.rate_var = tk.StringVar(value=f"{self.config.tariff.flat_rate:.2f}")
        ctk.CTkEntry(primary, textvariable=self.rate_var, width=160)\
            .grid(row=1, column=1, sticky="w", padx=(20, 0), pady=(0, 8))

        ctk.CTkLabel(primary, text="Re-alert every +Tk over budget",
                     font=("Segoe UI", 12, "bold")).grid(row=2, column=0,
                                                         sticky="w", pady=(6, 0))
        self.step_var = tk.StringVar(value=str(self.config.notify_step_tk))
        ctk.CTkEntry(primary, textvariable=self.step_var, width=160)\
            .grid(row=3, column=0, sticky="w", pady=(0, 8))

        self.notify_var = tk.BooleanVar(value=self.config.notify_on_breach)
        ctk.CTkCheckBox(primary, text="Notify me when over budget",
                        variable=self.notify_var)\
            .grid(row=3, column=1, sticky="w", padx=(20, 0), pady=(0, 8))

        ctk.CTkLabel(primary, text="Connection type (sets the rate)",
                     font=("Segoe UI", 12, "bold")).grid(row=4, column=0,
                                                         sticky="w", pady=(6, 0))
        self.connection_var = tk.StringVar(value=self.config.tariff.connection)
        ctk.CTkOptionMenu(
            primary, values=list(DEFAULT_RATE_BY_CONNECTION), width=160,
            variable=self.connection_var,
            command=lambda c: self.rate_var.set(
                f"{DEFAULT_RATE_BY_CONNECTION[c]:.2f}"))\
            .grid(row=5, column=0, sticky="w", pady=(0, 8))

        save_btn = ctk.CTkButton(primary, text="Save settings",
                                 command=self._save_settings, width=200)
        save_btn.grid(row=6, column=0, sticky="w", pady=(12, 0))

        self.save_feedback = ctk.CTkLabel(primary, text="",
                                          font=("Segoe UI", 11),
                                          text_color="#3fb950")
        self.save_feedback.grid(row=6, column=1, sticky="w",
                                padx=(20, 0), pady=(12, 0))

        # Tip for picking the right rate
        tip = ctk.CTkLabel(
            parent,
            text=("Tip: take your last DPDC bill, divide the total amount by\n"
                  "the units consumed — that's your effective Tk/kWh rate."),
            justify="left", font=("Segoe UI", 11), text_color="#7d8a98")
        tip.pack(anchor="w", padx=16, pady=(6, 2))

        # --- Advanced (collapsed look) --------------------------------------
        adv_header = ctk.CTkLabel(
            parent, text="Advanced (optional — for slab-accurate marginal cost)",
            font=("Segoe UI", 11, "bold"), text_color="#9aa7b5")
        adv_header.pack(anchor="w", padx=16, pady=(14, 2))

        adv = ctk.CTkFrame(parent, fg_color="#1d242d", corner_radius=8)
        adv.pack(fill="x", padx=16, pady=(0, 6))

        ctk.CTkLabel(adv, text="Rate mode",
                     font=("Segoe UI", 11)).grid(row=0, column=0,
                                                 sticky="w", padx=10, pady=(8, 0))
        self.mode_var = tk.StringVar(value=self.config.tariff.mode)
        ctk.CTkOptionMenu(adv, values=["flat", "tiered"],
                          variable=self.mode_var, width=140)\
            .grid(row=1, column=0, sticky="w", padx=10, pady=(0, 8))

        ctk.CTkLabel(adv, text="Household baseline (kWh / mo)",
                     font=("Segoe UI", 11)).grid(row=0, column=1,
                                                 sticky="w", padx=10, pady=(8, 0))
        self.base_var = tk.StringVar(value=str(self.config.tariff.baseline_household_kwh))
        ctk.CTkEntry(adv, textvariable=self.base_var, width=140)\
            .grid(row=1, column=1, sticky="w", padx=10, pady=(0, 8))

        ctk.CTkLabel(
            adv,
            text=("Tiered mode applies DPDC residential slabs on top of your\n"
                  "household's monthly baseline, plus 5%% VAT. Use flat mode if\n"
                  "you only care about PC-only consumption × a single rate."),
            justify="left", font=("Segoe UI", 10), text_color="#7d8a98")\
            .grid(row=2, column=0, columnspan=2, sticky="w", padx=10, pady=(0, 8))

        # --- Reference + notes ----------------------------------------------
        ref_btn = ctk.CTkButton(
            parent, text="Open DPDC tariff page (verify current rate)",
            command=lambda: __import__("webbrowser").open(
                "https://dpdc.org.bd/site/page/95eb8b16-7ed2-4ee4-bc60-9f8c20cb1aa7/Tariff-Rates"),
            fg_color="#1f3a5f", width=320)
        ref_btn.pack(anchor="w", padx=16, pady=(8, 4))

        notes = ctk.CTkLabel(
            parent,
            text=("DPDC residential (LT-A) tariff, June 2026:\n"
                  "    0-75 units = 5.26        301-400 = 9.62\n"
                  "    76-200     = 8.50        401-600 = 15.01\n"
                  "    201-300    = 9.10        > 600   = 17.35\n"
                  "    Lifeline (total 50 units or less) = 4.63\n"
                  "Commercial / office: 15.36 flat\n"
                  "commercial-tou: 18.43 (5pm-11pm), 13.82 other hours;\n"
                  "    the rate box is not used for PC cost\n"
                  "  • Wall draw = component draw / 0.85 (PSU efficiency).\n"
                  "  • NVIDIA GPU power is read live via NVML; CPU = TDP x utilisation."),
            justify="left",
            font=("Segoe UI", 11),
            text_color="#9aa7b5",
        )
        notes.pack(anchor="w", padx=16, pady=(4, 4))

    # --- callbacks ----------------------------------------------------------

    def _shrink(self) -> None:
        if self.on_shrink:
            self.on_shrink()

    def _save_inline(self) -> None:
        """Save just the limit + rate + notify from the top control bar."""
        try:
            self.config.budget_tk_monthly = float(self.inline_budget_var.get())
            self.config.tariff.flat_rate = float(self.inline_rate_var.get())
            self.config.notify_on_breach = bool(self.inline_notify_var.get())
            # Keep the advanced settings tab in sync if it exists
            if hasattr(self, "budget_var"):
                self.budget_var.set(str(self.config.budget_tk_monthly))
            if hasattr(self, "rate_var"):
                self.rate_var.set(f"{self.config.tariff.flat_rate:.2f}")
            if hasattr(self, "notify_var"):
                self.notify_var.set(self.config.notify_on_breach)
            self.config.save()
            self.inline_feedback.configure(text="Saved.", text_color="#3fb950")
        except ValueError:
            self.inline_feedback.configure(text="Invalid number.",
                                           text_color="#da3633")
        self.after(2500, lambda: self.inline_feedback.configure(text=""))

    def _save_settings(self) -> None:
        try:
            self.config.budget_tk_monthly = float(self.budget_var.get())
            self.config.notify_step_tk = float(self.step_var.get())
            self.config.notify_on_breach = bool(self.notify_var.get())
            self.config.tariff.mode = self.mode_var.get()
            self.config.tariff.flat_rate = float(self.rate_var.get())
            self.config.tariff.baseline_household_kwh = float(self.base_var.get())
            self.config.tariff.connection = self.connection_var.get()
            self.config.save()
            # Keep the top-bar rate box from overwriting this with an old value
            self.inline_rate_var.set(f"{self.config.tariff.flat_rate:.2f}")
            self.save_feedback.configure(text="Saved.", text_color="#3fb950")
        except ValueError:
            self.save_feedback.configure(text="Invalid number entered.",
                                         text_color="#da3633")
        self.after(2500, lambda: self.save_feedback.configure(text=""))

    # --- live refresh -------------------------------------------------------

    def _refresh(self) -> None:
        snap = self.tracker.last_snapshot()
        if snap:
            self.live_watts.configure(text=f"{snap.total_watts:.0f} W")
            self.breakdown.configure(
                text=f"CPU {snap.cpu_watts:.0f} W  ·  "
                     f"GPU {snap.gpu_watts:.0f} W  ·  "
                     f"Others {snap.other_watts:.0f} W")
            self.util_label.configure(
                text=f"CPU {snap.cpu_util:>3.0f}%\nGPU {snap.gpu_util:>3.0f}%")

        # Cards
        s_uptime = self.tracker.session_uptime_s()
        s_cost = self.tracker.session_cost_tk()
        s_kwh = self.tracker.session_kwh()
        self.session_card.update(
            _fmt_tk(s_cost),
            f"{_fmt_duration(s_uptime)}  ·  {s_kwh*1000:.1f} Wh")

        t_cost = self.tracker.today_cost_tk()
        t_uptime = self.tracker.today_runtime_s()
        t_kwh = self.tracker.today_kwh()
        self.today_card.update(
            _fmt_tk(t_cost),
            f"{_fmt_duration(t_uptime)}  ·  {t_kwh:.3f} kWh")

        m_cost = self.tracker.month_cost_tk()
        m_kwh = self.tracker.month_kwh()
        budget = self.config.budget_tk_monthly
        pct = (m_cost / budget) if budget > 0 else 0
        sub = f"{m_kwh:.2f} kWh  ·  budget {_fmt_tk(budget)}"
        self.month_card.update(_fmt_tk(m_cost), sub)

        boot_up = self.tracker.pc_boot_uptime_s()
        self.boot_card.update(_fmt_duration(boot_up), "uninterrupted")
        self.boot_label.configure(
            text=f"Boot uptime: {_fmt_duration(boot_up)}")

        # Budget bar
        self.budget_bar.set(min(1.0, pct))
        if pct >= 1.0:
            color = "#da3633"
            label = f"Over budget by {_fmt_tk(m_cost - budget)} ({pct*100:.0f}% of cap)"
        elif pct >= 0.8:
            color = "#d29922"
            label = f"Approaching budget — {_fmt_tk(m_cost)} of {_fmt_tk(budget)} ({pct*100:.0f}%)"
        else:
            color = "#3fb950"
            label = f"Within budget — {_fmt_tk(m_cost)} of {_fmt_tk(budget)} ({pct*100:.0f}%)"
        self.budget_bar.configure(progress_color=color)
        self.budget_label.configure(text=label)

        # History chart + table
        if hasattr(self, "history_chart"):
            values = [(k, v.get("cost_tk", cost_for_pc(v.get("kwh", 0.0),
                                                       self.config.tariff,
                                                       day_peak_kwh(v))))
                      for k, v in sorted(self.data.daily.items())]
            self.history_chart.set_data(values)
            self._refresh_history_table()

        # Status line
        self.status.configure(
            text=f"Poll interval {self.config.poll_interval_s:.1f}s  ·  "
                 f"Lifetime total: {self.data.total_kwh:.3f} kWh, "
                 f"{_fmt_tk(cost_for_pc(self.data.total_kwh, self.config.tariff, sum(day_peak_kwh(v) for v in list(self.data.daily.values()))))}")

        # Refresh house tab totals (PC share moves as today grows)
        try:
            if hasattr(self, "house_tab"):
                self.house_tab._recalc()
        except Exception:
            pass

        self.meter_tab.refresh()

        self.after(1500, self._refresh)

    def _refresh_history_table(self) -> None:
        # Clear previous rows
        wrap = self._history_table_wrap
        for child in wrap.winfo_children():
            info = child.grid_info()
            if info and int(info["row"]) > 0:
                child.destroy()
        rows = sorted(self.data.daily.items(), reverse=True)[:14]
        for r, (day, vals) in enumerate(rows, start=1):
            cost = vals.get("cost_tk", cost_for_pc(vals.get("kwh", 0.0),
                                                   self.config.tariff,
                                                   day_peak_kwh(vals)))
            cols = [day,
                    _fmt_duration(vals.get("runtime_s", 0.0)),
                    f"{vals.get('kwh', 0.0):.3f}",
                    f"{cost:.2f}"]
            for col, val in enumerate(cols):
                ctk.CTkLabel(wrap, text=val, font=("Segoe UI", 11),
                             anchor="w", width=140)\
                    .grid(row=r, column=col, padx=8, sticky="w")
