"""First-run setup wizard.

Asks the user once for the few things we can't auto-detect:
  1. PSU brand + model + total watts  (efficiency rating auto-derived)
  2. Monthly Tk budget
  3. Electricity rate (Tk per kWh)

Sets config.first_run_complete = True when finished. Future launches skip it.
"""
from __future__ import annotations

import tkinter as tk
from typing import Callable

import customtkinter as ctk

from tracker import AppConfig
from electricity import DEFAULT_RATE_BY_CONNECTION
from branding import APP_NAME, apply_window_icon
from psu_lookup import lookup as psu_lookup, all_brands


class SetupWizard(ctk.CTkToplevel):
    """Modal first-run wizard. Calls on_finish(config) when done."""

    WIDTH = 680
    HEIGHT = 680

    def __init__(self, master, config: AppConfig,
                 on_finish: Callable[[AppConfig], None]):
        super().__init__(master)
        self.config = config
        self.on_finish = on_finish

        self.title(f"{APP_NAME} — First-time Setup")
        self.geometry(f"{self.WIDTH}x{self.HEIGHT}")
        self.resizable(False, False)
        try:
            apply_window_icon(self)
        except Exception:
            pass
        self.transient(master)
        self.grab_set()
        self.protocol("WM_DELETE_WINDOW", self._on_skip)

        self._build_ui()
        self._center_on_screen()
        # Run an initial lookup in case config was pre-populated
        self.after(100, self._update_psu_preview)

    def _center_on_screen(self) -> None:
        self.update_idletasks()
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        x = (sw - self.WIDTH) // 2
        y = (sh - self.HEIGHT) // 2
        self.geometry(f"+{x}+{y}")

    # --- UI -----------------------------------------------------------------

    def _build_ui(self) -> None:
        # Header
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=24, pady=(20, 4))
        ctk.CTkLabel(header, text=f"Welcome to {APP_NAME}",
                     font=("Segoe UI", 20, "bold")).pack(anchor="w")
        ctk.CTkLabel(
            header,
            text=("Tin ta jinish ekbar set kore din — tarpor app ta apne apne "
                  "everything track korbe."),
            font=("Segoe UI", 11), text_color="#9aa7b5",
            wraplength=self.WIDTH - 48, justify="left"
        ).pack(anchor="w", pady=(2, 0))

        # --- Section 1: PSU ------------------------------------------------
        sec1 = ctk.CTkFrame(self, fg_color="#1a2230", corner_radius=10)
        sec1.pack(fill="x", padx=24, pady=(14, 6))
        ctk.CTkLabel(sec1, text="1.  PSU (Power Supply)",
                     font=("Segoe UI", 13, "bold"))\
            .pack(anchor="w", padx=14, pady=(10, 0))
        ctk.CTkLabel(
            sec1,
            text=("PSU er gaye jeta lekha — brand, model, total watt. "
                  "Apne apne efficiency rating beriye ashbe (~90% Gold, etc.)."),
            font=("Segoe UI", 10), text_color="#7d8a98",
            wraplength=self.WIDTH - 80, justify="left"
        ).pack(anchor="w", padx=14, pady=(0, 6))

        row1 = ctk.CTkFrame(sec1, fg_color="transparent")
        row1.pack(fill="x", padx=14, pady=(0, 6))

        # Brand
        ctk.CTkLabel(row1, text="Brand", font=("Segoe UI", 11),
                     text_color="#9aa7b5", width=70, anchor="w")\
            .grid(row=0, column=0, sticky="w")
        self.brand_var = tk.StringVar(value="Corsair")
        self.brand_menu = ctk.CTkOptionMenu(
            row1, values=all_brands(), variable=self.brand_var,
            width=210, command=lambda *_: self._update_psu_preview())
        self.brand_menu.grid(row=0, column=1, sticky="w", padx=(0, 12))

        # Model
        ctk.CTkLabel(row1, text="Model", font=("Segoe UI", 11),
                     text_color="#9aa7b5", width=70, anchor="w")\
            .grid(row=0, column=2, sticky="w")
        self.model_var = tk.StringVar(value="RM850")
        model_entry = ctk.CTkEntry(row1, textvariable=self.model_var,
                                   width=200,
                                   placeholder_text="e.g. RM850")
        model_entry.grid(row=0, column=3, sticky="w")
        self.model_var.trace_add("write", lambda *_: self._update_psu_preview())

        # Watt
        row1b = ctk.CTkFrame(sec1, fg_color="transparent")
        row1b.pack(fill="x", padx=14, pady=(0, 4))
        ctk.CTkLabel(row1b, text="Total wattage", font=("Segoe UI", 11),
                     text_color="#9aa7b5", width=110, anchor="w")\
            .grid(row=0, column=0, sticky="w")
        self.watts_var = tk.StringVar(value="850")
        ctk.CTkEntry(row1b, textvariable=self.watts_var, width=110,
                     placeholder_text="e.g. 850")\
            .grid(row=0, column=1, sticky="w")
        ctk.CTkLabel(row1b, text="W  (e.g. 550, 650, 850, 1000)",
                     font=("Segoe UI", 10), text_color="#7d8a98")\
            .grid(row=0, column=2, sticky="w", padx=(8, 0))

        # Detected rating display
        self.psu_preview = ctk.CTkLabel(
            sec1, text="",
            font=("Segoe UI", 11, "bold"),
            text_color="#3fb950",
            wraplength=self.WIDTH - 80, justify="left")
        self.psu_preview.pack(anchor="w", padx=14, pady=(8, 10))

        # --- Section 2: Monthly limit --------------------------------------
        sec2 = ctk.CTkFrame(self, fg_color="#1a2230", corner_radius=10)
        sec2.pack(fill="x", padx=24, pady=6)
        ctk.CTkLabel(sec2, text="2.  Monthly limit (Tk)",
                     font=("Segoe UI", 13, "bold"))\
            .pack(anchor="w", padx=14, pady=(10, 0))
        ctk.CTkLabel(
            sec2,
            text="PC er biddut khorochcer monthly cap. Cross hole notification ashbe.",
            font=("Segoe UI", 10), text_color="#7d8a98")\
            .pack(anchor="w", padx=14, pady=(0, 6))
        self.budget_var = tk.StringVar(value=str(int(self.config.budget_tk_monthly)))
        row2 = ctk.CTkFrame(sec2, fg_color="transparent")
        row2.pack(fill="x", padx=14, pady=(0, 12))
        ctk.CTkEntry(row2, textvariable=self.budget_var, width=140,
                     font=("Segoe UI", 14, "bold"))\
            .pack(side="left")
        ctk.CTkLabel(row2, text="Tk / month  (e.g. 500)",
                     font=("Segoe UI", 11), text_color="#9aa7b5")\
            .pack(side="left", padx=(10, 0))

        # --- Section 3: Rate -----------------------------------------------
        sec3 = ctk.CTkFrame(self, fg_color="#1a2230", corner_radius=10)
        sec3.pack(fill="x", padx=24, pady=6)
        ctk.CTkLabel(sec3, text="3.  Electricity rate (Tk per kWh)",
                     font=("Segoe UI", 13, "bold"))\
            .pack(anchor="w", padx=14, pady=(10, 0))
        ctk.CTkLabel(
            sec3,
            text=("Apnar DPDC bill nin — total amount ÷ total units = effective rate. "
                  "Na janle nicher line type bachai korlei rate boshe jabe."),
            font=("Segoe UI", 10), text_color="#7d8a98",
            wraplength=self.WIDTH - 80, justify="left")\
            .pack(anchor="w", padx=14, pady=(0, 6))
        self.rate_var = tk.StringVar(value=f"{self.config.tariff.flat_rate:.2f}")
        self.connection_var = tk.StringVar(value=self.config.tariff.connection)
        kinds = ctk.CTkFrame(sec3, fg_color="transparent")
        kinds.pack(fill="x", padx=14, pady=(0, 8))
        for value, label in (("residential", "Basa (residential)"),
                             ("commercial", "Commercial / office"),
                             ("commercial-tou", "Commercial (peak/off-peak)")):
            ctk.CTkRadioButton(
                kinds, text=label, value=value, variable=self.connection_var,
                font=("Segoe UI", 11),
                command=lambda: self.rate_var.set(
                    f"{DEFAULT_RATE_BY_CONNECTION[self.connection_var.get()]:.2f}"))\
                .pack(side="left", padx=(0, 18))
        row3 = ctk.CTkFrame(sec3, fg_color="transparent")
        row3.pack(fill="x", padx=14, pady=(0, 12))
        ctk.CTkEntry(row3, textvariable=self.rate_var, width=140,
                     font=("Segoe UI", 14, "bold"))\
            .pack(side="left")
        ctk.CTkLabel(row3, text="Tk / kWh  (VAT soho)",
                     font=("Segoe UI", 11), text_color="#9aa7b5")\
            .pack(side="left", padx=(10, 0))

        # --- Footer buttons -------------------------------------------------
        footer = ctk.CTkFrame(self, fg_color="transparent")
        footer.pack(fill="x", padx=24, pady=(12, 14))
        self.err_label = ctk.CTkLabel(footer, text="",
                                       font=("Segoe UI", 11),
                                       text_color="#da3633")
        self.err_label.pack(side="left")
        ctk.CTkButton(footer, text="Save and start",
                      width=160, height=36,
                      font=("Segoe UI", 12, "bold"),
                      command=self._on_finish)\
            .pack(side="right")
        ctk.CTkButton(footer, text="Skip (use defaults)",
                      width=160, height=36,
                      fg_color="transparent", border_width=1,
                      command=self._on_skip)\
            .pack(side="right", padx=(0, 8))

    # --- live PSU lookup preview --------------------------------------------

    def _update_psu_preview(self) -> None:
        brand = self.brand_var.get()
        model = self.model_var.get()
        if not model:
            self.psu_preview.configure(
                text="Type your PSU model above to detect efficiency.",
                text_color="#7d8a98")
            return
        result = psu_lookup(brand, model)
        if result:
            rating = result["rating"].capitalize()
            eff = result["efficiency"] * 100
            self.psu_preview.configure(
                text=f"Detected: 80+ {rating} ({eff:.0f}% efficient at typical load)",
                text_color="#3fb950")
        else:
            self.psu_preview.configure(
                text=("Not in database — will use safe default 85%. "
                      "You can update later from Settings."),
                text_color="#d29922")

    # --- callbacks ----------------------------------------------------------

    def _on_skip(self) -> None:
        self.config.first_run_complete = True
        self.config.save()
        self._close_and_finish()

    def _on_finish(self) -> None:
        try:
            budget = float(self.budget_var.get())
            rate = float(self.rate_var.get())
            if budget <= 0 or rate <= 0:
                raise ValueError
        except ValueError:
            self.err_label.configure(text="Budget and rate must be positive numbers.")
            return

        # Optional fields — ignore parse failures
        try:
            watts = max(50, int(float(self.watts_var.get())))
        except Exception:
            watts = 0

        brand = self.brand_var.get()
        model = self.model_var.get().strip()
        result = psu_lookup(brand, model)
        if result:
            rating = result["rating"]
            efficiency = result["efficiency"]
        else:
            rating = "unknown"
            efficiency = 0.85  # safe default

        self.config.psu_rating = rating
        self.config.psu_efficiency = efficiency
        if hasattr(self.config, "psu_brand"):
            self.config.psu_brand = brand
        if hasattr(self.config, "psu_model"):
            self.config.psu_model = model
        if hasattr(self.config, "psu_watts"):
            self.config.psu_watts = watts
        self.config.budget_tk_monthly = budget
        self.config.tariff.flat_rate = rate
        self.config.tariff.connection = self.connection_var.get()
        self.config.first_run_complete = True
        self.config.save()
        self._close_and_finish()

    def _close_and_finish(self) -> None:
        try:
            self.grab_release()
        except Exception:
            pass
        self.destroy()
        try:
            self.on_finish(self.config)
        except Exception:
            pass


def needs_setup(config: AppConfig) -> bool:
    return not config.first_run_complete
