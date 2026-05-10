"""Tiny floating widget — just shows running cost. Always on top, draggable.

This is the default view. The full dashboard (gui.Dashboard) is still available
from the tray menu or by clicking 'Details' on the mini widget.
"""
from __future__ import annotations

import tkinter as tk

import customtkinter as ctk

from tracker import Tracker, AppConfig, DataStore
from branding import apply_window_icon as _apply_window_icon


def _fmt_tk(amount: float) -> str:
    return f"Tk {amount:,.2f}"


def _fmt_duration_short(seconds: float) -> str:
    s = int(max(0, seconds))
    h, s = divmod(s, 3600)
    m, s = divmod(s, 60)
    if h:
        return f"{h}h {m}m"
    if m:
        return f"{m}m {s}s"
    return f"{s}s"


class MiniWidget(ctk.CTk):
    """A small always-on-top floating widget."""

    WIDTH = 360
    HEIGHT = 200

    def __init__(self,
                 tracker: Tracker,
                 config: AppConfig,
                 data: DataStore,
                 on_open_details=None,
                 on_quit=None):
        super().__init__()
        self.tracker = tracker
        self.config = config
        self.data = data
        self.on_open_details = on_open_details
        self.on_quit_cb = on_quit

        self.title("Biddut Meter")
        self.geometry(f"{self.WIDTH}x{self.HEIGHT}")
        self.minsize(self.WIDTH, self.HEIGHT)
        self.resizable(False, False)
        self.attributes("-topmost", True)
        _apply_window_icon(self)

        # Position bottom-right of the primary screen
        self.update_idletasks()
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        x = sw - self.WIDTH - 24
        y = sh - self.HEIGHT - 80
        self.geometry(f"+{x}+{y}")

        self._build_ui()
        self._make_draggable()
        self._refresh()

    # --- UI -----------------------------------------------------------------

    def _build_ui(self) -> None:
        # Top: label + tiny buttons
        top = ctk.CTkFrame(self, fg_color="transparent", height=24)
        top.pack(fill="x", padx=10, pady=(8, 0))
        ctk.CTkLabel(top, text="Biddut Meter  ·  eto Tk khoroch hoise",
                     font=("Segoe UI", 11),
                     text_color="#9aa7b5").pack(side="left")

        # The "..." menu button
        self.menu_btn = ctk.CTkButton(top, text="...", width=28, height=20,
                                      fg_color="transparent",
                                      hover_color="#243140",
                                      text_color="#9aa7b5",
                                      command=self._show_menu)
        self.menu_btn.pack(side="right")

        # Big cost
        self.cost_label = ctk.CTkLabel(self, text="Tk 0.00",
                                       font=("Segoe UI", 38, "bold"),
                                       text_color="#3da6ff")
        self.cost_label.pack(pady=(2, 0))

        self.month_sub = ctk.CTkLabel(self, text="this month",
                                      font=("Segoe UI", 10),
                                      text_color="#7d8a98")
        self.month_sub.pack()

        # Budget progress bar
        self.bar = ctk.CTkProgressBar(self, height=8)
        self.bar.set(0)
        self.bar.pack(fill="x", padx=14, pady=(8, 2))

        # Bottom: today, session, live W
        bot = ctk.CTkFrame(self, fg_color="transparent")
        bot.pack(fill="x", padx=12, pady=(4, 10))
        bot.grid_columnconfigure(0, weight=1)
        bot.grid_columnconfigure(1, weight=1)
        bot.grid_columnconfigure(2, weight=1)

        self.today_lbl = ctk.CTkLabel(bot, text="Today\nTk 0.00",
                                      font=("Segoe UI", 10),
                                      text_color="#cbd3da", justify="center")
        self.today_lbl.grid(row=0, column=0, sticky="ew")

        self.session_lbl = ctk.CTkLabel(bot, text="Session\nTk 0.00",
                                        font=("Segoe UI", 10),
                                        text_color="#cbd3da", justify="center")
        self.session_lbl.grid(row=0, column=1, sticky="ew")

        self.now_lbl = ctk.CTkLabel(bot, text="Right now\n0 W",
                                    font=("Segoe UI", 10),
                                    text_color="#cbd3da", justify="center")
        self.now_lbl.grid(row=0, column=2, sticky="ew")

    def _make_draggable(self) -> None:
        # Let the user drag the widget by clicking anywhere on it
        def start(e):
            self._drag_x = e.x_root - self.winfo_x()
            self._drag_y = e.y_root - self.winfo_y()

        def move(e):
            x = e.x_root - self._drag_x
            y = e.y_root - self._drag_y
            self.geometry(f"+{x}+{y}")

        for w in (self, self.cost_label, self.month_sub):
            w.bind("<Button-1>", start)
            w.bind("<B1-Motion>", move)

    def _show_menu(self) -> None:
        menu = tk.Menu(self, tearoff=0, bg="#1d242d", fg="#cbd3da",
                       activebackground="#243140", activeforeground="#ffffff",
                       bd=0)
        menu.add_command(label="↗  Expand to full view",
                         command=lambda: self.on_open_details and self.on_open_details())
        menu.add_separator()
        menu.add_command(label="Quit Biddut Monitor",
                         command=lambda: self.on_quit_cb and self.on_quit_cb())
        try:
            menu.tk_popup(self.winfo_pointerx(), self.winfo_pointery())
        finally:
            menu.grab_release()

    # --- live refresh -------------------------------------------------------

    def _refresh(self) -> None:
        m_cost = self.tracker.month_cost_tk()
        budget = self.config.budget_tk_monthly
        pct = (m_cost / budget) if budget > 0 else 0

        self.cost_label.configure(text=_fmt_tk(m_cost))
        # Colour the big number based on budget status
        if pct >= 1.0:
            self.cost_label.configure(text_color="#ff5d5d")
            self.month_sub.configure(text=f"this month  ·  OVER budget "
                                          f"({_fmt_tk(m_cost - budget)})")
        elif pct >= 0.8:
            self.cost_label.configure(text_color="#f3b13d")
            self.month_sub.configure(text=f"this month  ·  {pct*100:.0f}% of "
                                          f"{_fmt_tk(budget)}")
        else:
            self.cost_label.configure(text_color="#3da6ff")
            self.month_sub.configure(text=f"this month  ·  "
                                          f"{_fmt_tk(budget - m_cost)} left "
                                          f"of {_fmt_tk(budget)}")

        self.bar.set(min(1.0, pct))
        if pct >= 1.0:
            self.bar.configure(progress_color="#da3633")
        elif pct >= 0.8:
            self.bar.configure(progress_color="#d29922")
        else:
            self.bar.configure(progress_color="#3fb950")

        # Today
        t_cost = self.tracker.today_cost_tk()
        t_run = self.tracker.today_runtime_s()
        self.today_lbl.configure(
            text=f"Today\n{_fmt_tk(t_cost)}\n{_fmt_duration_short(t_run)}")

        # Session
        s_cost = self.tracker.session_cost_tk()
        s_run = self.tracker.session_uptime_s()
        self.session_lbl.configure(
            text=f"Session\n{_fmt_tk(s_cost)}\n{_fmt_duration_short(s_run)}")

        # Live W
        snap = self.tracker.last_snapshot()
        watts = snap.total_watts if snap else 0
        self.now_lbl.configure(text=f"Right now\n{watts:.0f} W")

        self.after(1500, self._refresh)
