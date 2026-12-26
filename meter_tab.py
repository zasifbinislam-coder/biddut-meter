"""The 'Meter' page: what the whole house is using, from the house meter."""
from __future__ import annotations

from datetime import date
from typing import Callable

import customtkinter as ctk

from electricity import TariffConfig
from meter import MeterClient, cost, normalise_address


class MeterTab:
    def __init__(self, parent, client: MeterClient,
                 get_tariff: Callable[[], TariffConfig]):
        self.client = client
        self.get_tariff = get_tariff
        self._build(parent)
        self.refresh()

    def _build(self, parent) -> None:
        ctk.CTkLabel(parent, text="House Meter", font=("Segoe UI", 16, "bold"))\
            .pack(anchor="w", padx=4, pady=(4, 2))
        ctk.CTkLabel(parent, text="Main line er meter theke pura basha r asol hisab.",
                     font=("Segoe UI", 10), text_color="#9aa7b5")\
            .pack(anchor="w", padx=4, pady=(0, 8))

        bar = ctk.CTkFrame(parent, fg_color="transparent")
        bar.pack(fill="x", padx=4)
        ctk.CTkLabel(bar, text="Device address", font=("Segoe UI", 11))\
            .pack(side="left", padx=(0, 8))
        self.address_var = ctk.StringVar(value=self.client.store.address)
        entry = ctk.CTkEntry(bar, textvariable=self.address_var, width=220,
                             placeholder_text="192.168.0.50")
        entry.pack(side="left")
        entry.bind("<Return>", lambda _e: self.save_address())
        ctk.CTkButton(bar, text="Save", width=70, fg_color="#1f3a5f",
                      command=self.save_address).pack(side="left", padx=8)

        self.status = ctk.CTkLabel(parent, text="", font=("Segoe UI", 11),
                                   anchor="w", justify="left", wraplength=560)
        self.status.pack(fill="x", padx=4, pady=(6, 8))

        grid = ctk.CTkFrame(parent, fg_color="transparent")
        grid.pack(fill="x")
        for col in range(6):
            grid.grid_columnconfigure(col, weight=1, uniform="meter")

        def card(row: int, col: int, span: int, label: str):
            frame = ctk.CTkFrame(grid, corner_radius=12)
            frame.grid(row=row, column=col, columnspan=span, padx=4, pady=4,
                       sticky="nsew")
            ctk.CTkLabel(frame, text=label, font=("Segoe UI", 11),
                         text_color="#9aa7b5").pack(anchor="w", padx=14, pady=(10, 0))
            value = ctk.CTkLabel(frame, text="—", font=("Segoe UI", 22, "bold"))
            value.pack(anchor="w", padx=14)
            sub = ctk.CTkLabel(frame, text="", font=("Segoe UI", 11),
                               text_color="#7d8a98")
            sub.pack(anchor="w", padx=14, pady=(0, 10))
            return value, sub

        self.watts, _ = card(0, 0, 2, "Watts now")
        self.volts, _ = card(0, 2, 2, "Voltage")
        self.amps, _ = card(0, 4, 2, "Current")
        self.today, self.today_sub = card(1, 0, 3, "Today")
        self.month, self.month_sub = card(1, 3, 3, "This month")

    def save_address(self) -> None:
        address = normalise_address(self.address_var.get())
        self.address_var.set(address)
        self.client.store.address = address
        self.client.reset()
        try:
            self.client.store.save()
        except OSError as e:
            print(f"[meter] save error: {e}")
        self.refresh()

    def refresh(self) -> None:
        live = self.client.live
        if not self.client.store.address:
            text, color = "Device er address likhe Save chapun.", "#9aa7b5"
        elif live and live.fake:
            text, color = "Demo data (nokol device). Save kora hocche na.", "#d29922"
        elif live:
            text, color = "Connected", "#3fb950"
        elif self.client.sensor_fault:
            text = ("Device paoa geche, kintu PZEM sara dicche na. "
                    "Wiring ar PZEM er bidyut check korun.")
            color = "#d29922"
        elif self.client.error:
            text = ("Device sara dicche na. Address ar WiFi check korun. "
                    "Niche ager joma hisab ache.")
            color = "#d29922"
        else:
            text, color = "Connect hocche...", "#9aa7b5"
        self.status.configure(text=text, text_color=color)

        self.watts.configure(text=f"{live.w:.0f} W" if live else "—")
        self.volts.configure(text=f"{live.v:.0f} V" if live else "—")
        self.amps.configure(text=f"{live.a:.2f} A" if live else "—")

        tariff = self.get_tariff()
        today = date.today().isoformat()
        for prefix, value, sub in ((today, self.today, self.today_sub),
                                   (today[:7], self.month, self.month_sub)):
            kwh, peak = self.client.view.kwh(prefix)
            # Today's money is its share of the month, so slabs add up.
            month_kwh, month_peak = self.client.view.kwh(today[:7])
            tk = cost(month_kwh, month_peak, tariff)
            if prefix == today:
                tk = tk * kwh / month_kwh if month_kwh else 0.0
            value.configure(text=f"Tk {tk:,.2f}")
            sub.configure(text=f"{kwh:.2f} units  ·  estimate")
