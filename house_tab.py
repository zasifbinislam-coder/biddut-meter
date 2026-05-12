"""House Electricity Calculator tab for the dashboard.

Dynamic row-based editor: pick appliance type (auto-fills wattage), enter
quantity and hours/day, see live daily + monthly cost. Auto-saves to JSON
on every edit.
"""
from __future__ import annotations

import tkinter as tk
from typing import Callable, List

import customtkinter as ctk

from house import (HouseAppliance, HouseConfig, preset_names, preset_watts)


def _fmt_tk(v: float) -> str:
    return f"Tk {v:,.2f}"


class ApplianceRow(ctk.CTkFrame):
    """One editable appliance row."""

    def __init__(self, master, appliance: HouseAppliance,
                 on_change: Callable[[], None],
                 on_delete: Callable[["ApplianceRow"], None]):
        super().__init__(master, fg_color="transparent")
        self.appliance = appliance
        self.on_change = on_change
        self.on_delete = on_delete

        # Type dropdown
        self.type_var = tk.StringVar(value=appliance.name
                                     if appliance.name in preset_names()
                                     else "Custom")
        self.type_menu = ctk.CTkOptionMenu(
            self, values=preset_names(), variable=self.type_var,
            width=230, command=self._on_type_change)
        self.type_menu.grid(row=0, column=0, padx=(0, 6), pady=2, sticky="w")

        # Watts entry
        self.watts_var = tk.StringVar(value=str(appliance.watts))
        e = ctk.CTkEntry(self, textvariable=self.watts_var, width=60,
                         font=("Segoe UI", 11))
        e.grid(row=0, column=1, padx=2, pady=2)
        self.watts_var.trace_add("write", lambda *_: self._on_field_change())

        ctk.CTkLabel(self, text="W ×", font=("Segoe UI", 10),
                     text_color="#7d8a98").grid(row=0, column=2, padx=2)

        # Qty entry
        self.qty_var = tk.StringVar(value=str(appliance.qty))
        ctk.CTkEntry(self, textvariable=self.qty_var, width=44,
                     font=("Segoe UI", 11))\
            .grid(row=0, column=3, padx=2)
        self.qty_var.trace_add("write", lambda *_: self._on_field_change())

        ctk.CTkLabel(self, text="× ", font=("Segoe UI", 10),
                     text_color="#7d8a98").grid(row=0, column=4, padx=2)

        # Hours/day entry
        self.hrs_var = tk.StringVar(value=str(appliance.hours_per_day))
        ctk.CTkEntry(self, textvariable=self.hrs_var, width=50,
                     font=("Segoe UI", 11))\
            .grid(row=0, column=5, padx=2)
        self.hrs_var.trace_add("write", lambda *_: self._on_field_change())

        ctk.CTkLabel(self, text="h/day  =", font=("Segoe UI", 10),
                     text_color="#7d8a98").grid(row=0, column=6, padx=(2, 10))

        # Daily kWh display
        self.kwh_label = ctk.CTkLabel(self, text="0.000 kWh",
                                       font=("Segoe UI", 11, "bold"),
                                       text_color="#cbd3da", anchor="e",
                                       width=90)
        self.kwh_label.grid(row=0, column=7, padx=4, sticky="e")

        # Daily Tk display
        self.tk_label = ctk.CTkLabel(self, text="Tk 0.00",
                                      font=("Segoe UI", 11, "bold"),
                                      text_color="#3da6ff", anchor="e",
                                      width=90)
        self.tk_label.grid(row=0, column=8, padx=4, sticky="e")

        # Delete button
        del_btn = ctk.CTkButton(self, text="✕", width=28, height=24,
                                fg_color="transparent",
                                hover_color="#3a1a1a",
                                text_color="#9aa7b5",
                                command=lambda: self.on_delete(self))
        del_btn.grid(row=0, column=9, padx=(6, 0))

    def _on_type_change(self, value: str) -> None:
        self.appliance.name = value
        # If user selects a preset, auto-fill its default wattage
        if value != "Custom":
            w = preset_watts(value)
            self.watts_var.set(str(w))   # this fires _on_field_change
        else:
            self._on_field_change()

    def _on_field_change(self) -> None:
        try:
            self.appliance.watts = max(0, int(float(self.watts_var.get() or 0)))
        except Exception:
            pass
        try:
            self.appliance.qty = max(0, int(float(self.qty_var.get() or 0)))
        except Exception:
            pass
        try:
            self.appliance.hours_per_day = max(0.0,
                min(24.0, float(self.hrs_var.get() or 0)))
        except Exception:
            pass
        self.on_change()

    def refresh_costs(self, rate_tk_per_kwh: float) -> None:
        kwh = self.appliance.daily_kwh()
        cost = kwh * rate_tk_per_kwh
        self.kwh_label.configure(text=f"{kwh:.3f} kWh")
        self.tk_label.configure(text=_fmt_tk(cost))


class HouseTab:
    """Builds the contents of the 'House Calculator' tab."""

    def __init__(self, parent, house_cfg: HouseConfig,
                 get_rate: Callable[[], float],
                 get_pc_daily_tk: Callable[[], float] = lambda: 0.0):
        self.parent = parent
        self.cfg = house_cfg
        self.get_rate = get_rate
        self.get_pc_daily_tk = get_pc_daily_tk
        self.rows: List[ApplianceRow] = []
        self._build()

    def _build(self) -> None:
        # Header
        hdr = ctk.CTkLabel(
            self.parent,
            text="House Electricity Calculator",
            font=("Segoe UI", 14, "bold"))
        hdr.pack(anchor="w", padx=4, pady=(4, 2))
        sub = ctk.CTkLabel(
            self.parent,
            text=("Apnar basha er sob appliance er hisab — fan, light, fridge, "
                  "TV, AC etc. Wizard er rate (Tk/kWh) niye real-time cost dekhay."),
            font=("Segoe UI", 10), text_color="#9aa7b5",
            justify="left")
        sub.pack(anchor="w", padx=4, pady=(0, 8))

        # Column headers
        col_hdr = ctk.CTkFrame(self.parent, fg_color="transparent")
        col_hdr.pack(fill="x", padx=4)
        for col, text, w in [
            (0, "Appliance",  230),
            (1, "Watts",      60),
            (2, "",           20),
            (3, "Qty",        44),
            (4, "",           14),
            (5, "Hr/day",     50),
            (6, "",           50),
            (7, "kWh/day",    90),
            (8, "Tk/day",     90),
            (9, "",           28),
        ]:
            lbl = ctk.CTkLabel(col_hdr, text=text, width=w, anchor="w",
                               font=("Segoe UI", 10, "bold"),
                               text_color="#7d8a98")
            lbl.grid(row=0, column=col, padx=4 if col in (0, 7, 8) else 2,
                     pady=(0, 4), sticky="w" if col == 0 else "e")

        # Scrollable area for rows
        self.container = ctk.CTkScrollableFrame(self.parent, fg_color="transparent",
                                                 height=210)
        self.container.pack(fill="both", expand=True, padx=4, pady=(0, 4))

        # Populate with existing config
        for a in list(self.cfg.appliances):
            self._add_row_widget(a)

        # Add-appliance + Total bar
        bottom = ctk.CTkFrame(self.parent, fg_color="transparent")
        bottom.pack(fill="x", padx=4, pady=(6, 4))

        add_btn = ctk.CTkButton(bottom, text="+ Add appliance",
                                width=160, height=30,
                                fg_color="#1f3a5f",
                                command=self._add_blank_row)
        add_btn.pack(side="left")

        self.total_label = ctk.CTkLabel(
            bottom, text="Daily: Tk 0.00  ·  Monthly: Tk 0.00",
            font=("Segoe UI", 12, "bold"), text_color="#3fb950")
        self.total_label.pack(side="right")

        self.pc_share_label = ctk.CTkLabel(
            self.parent, text="",
            font=("Segoe UI", 10), text_color="#7d8a98",
            justify="right")
        self.pc_share_label.pack(anchor="e", padx=8, pady=(0, 4))

        self._recalc()

    # --- row management -----------------------------------------------------

    def _add_row_widget(self, appliance: HouseAppliance) -> None:
        row = ApplianceRow(self.container, appliance,
                            on_change=self._on_row_change,
                            on_delete=self._on_row_delete)
        row.pack(fill="x", pady=1)
        self.rows.append(row)

    def _add_blank_row(self) -> None:
        a = HouseAppliance(name="Ceiling fan", watts=75, qty=1, hours_per_day=6)
        self.cfg.appliances.append(a)
        self._add_row_widget(a)
        self._save_and_recalc()

    def _on_row_change(self) -> None:
        self._save_and_recalc()

    def _on_row_delete(self, row: ApplianceRow) -> None:
        try:
            self.cfg.appliances.remove(row.appliance)
        except ValueError:
            pass
        self.rows.remove(row)
        row.destroy()
        self._save_and_recalc()

    def _save_and_recalc(self) -> None:
        try:
            self.cfg.save()
        except Exception as e:
            print(f"[house] save error: {e}")
        self._recalc()

    def _recalc(self) -> None:
        rate = self.get_rate()
        for r in self.rows:
            r.refresh_costs(rate)
        daily_kwh = self.cfg.total_daily_kwh()
        daily_tk = daily_kwh * rate
        monthly_tk = daily_tk * 30
        self.total_label.configure(
            text=(f"Daily: Tk {daily_tk:,.2f}  ({daily_kwh:.2f} kWh)   ·   "
                  f"Monthly est: Tk {monthly_tk:,.0f}"))
        pc_tk = self.get_pc_daily_tk()
        if pc_tk > 0 and daily_tk > 0:
            share = (pc_tk / daily_tk) * 100
            self.pc_share_label.configure(
                text=f"PC (today, actual): Tk {pc_tk:.2f}  ·  "
                     f"{share:.1f}% of house total")
        else:
            self.pc_share_label.configure(text="")
