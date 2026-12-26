# Biddut Meter

PC electricity cost tracker for Bangladesh — measures how much your computer is costing you in real Taka, with a monthly budget alert.

![Biddut Meter](assets/icon.png)

## What it does

- **Live wattage** — reads NVIDIA GPU power directly via NVML, and (when run as admin) CPU package power from Intel RAPL via LibreHardwareMonitor. Falls back to TDP × utilisation estimate where real sensors aren't available.
- **Component detection** — auto-detects CPU, GPU, RAM, storage, motherboard, fans and monitor on Windows.
- **Cost calculation** — DPDC residential tariff (with optional tiered marginal-cost mode that accounts for which slab your household total lands in). Defaults to a simple flat Tk/kWh.
- **Budget alerts** — set a monthly Taka limit; Windows toast pops when you cross it (re-alerts every +Tk N over).
- **Two views**
  - **Dashboard** (default, 860×680) — big cost number, inline budget + rate input, live components, history chart, advanced settings.
  - **Overlay** (360×200, always-on-top, draggable) — just the running cost, for when you don't need the full view.
- **Persistent history** — daily kWh / cost / runtime stored in `data.json`, survives restarts.
- **Tray icon** — keeps the app alive in the background; right-click for show / quit.

## Install

Grab `BiddutMeter-Setup-1.0.0.exe` from the [Releases page](https://github.com/zasifbinislam-coder/biddut-meter/releases) and double-click. The installer bundles Python, all dependencies, and the LibreHardwareMonitor sensor library — nothing else to install separately.

The app requests administrator elevation at launch (needed to read Intel RAPL counters for accurate CPU power). Without admin it still works, but CPU power falls back to an estimate.

## Run from source

Requires Python 3.10+ on Windows.

```cmd
pip install -r requirements.txt
python main.py
```

For the LibreHardwareMonitor integration, `lib\LibreHardwareMonitorLib.dll` and its dependencies are bundled in the `lib/` folder. They're loaded at runtime via [pythonnet](https://pypi.org/project/pythonnet/).

## Build the installer

```cmd
pyinstaller BiddutMeter.spec --noconfirm --clean
"%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" installer.iss
```

The installer lands in `dist_installer\`.

## Build the macOS app and DMG

```sh
pip install psutil customtkinter pillow pyinstaller
./build_mac.sh
```

The DMG lands in `dist_installer/`. It is built for the Mac's own architecture and is not signed or notarized, so a downloaded copy needs approval in System Settings > Privacy & Security. All wattage on macOS is an estimate, and there is no menu bar icon: click the Dock icon to reopen the window.

## House meter

The **Meter** page shows what the whole house is using, read over home WiFi from
an ESP32 with a PZEM-004T on the incoming line. Enter the device's address once.
The money shown is an estimate: your tariff applied to the units, without the
fixed charges. Parts, wiring and flashing are in `firmware/README.md`.

To try the page without the hardware, run `python tools/fake_meter.py` and enter
`127.0.0.1:8080`.

## Android bill calculator

A separate offline app in `android/`: add appliances, get the estimated monthly bill (June 2026 residential or commercial rate, 5% VAT, no fixed charges). It does not measure the PC.

```sh
node tests/calc_test.js   # must agree with electricity.py and house.py
android/build.sh          # needs JDK 17 and the Android SDK
```

The APK is signed with the local debug key, which is fine for your own phone but not for publishing.

## Files

| File | Purpose |
|------|---------|
| `main.py` | Entry point |
| `gui.py` | Dashboard (full view) |
| `mini.py` | Overlay widget |
| `tracker.py` | Uptime + kWh accumulation + budget alerts + persistence |
| `power.py` | Live wattage estimation (combines LHM / NVML / TDP fallback) |
| `sensors.py` | LibreHardwareMonitor .NET interop via pythonnet |
| `hardware.py` | Component detection + TDP database |
| `electricity.py` | DPDC residential tariff calculator |
| `notifier.py` | Windows toast notifications |
| `tray.py` | System tray icon |
| `branding.py` | App name / icon resolution (handles frozen-exe mode) |
| `make_icon.py` | Regenerates `assets/icon.ico` |
| `BiddutMeter.spec` | PyInstaller build spec |
| `installer.iss` | Inno Setup installer script |

## Tariff source

Energy rates are based on the DPDC residential (LT-A) schedule set by BERC, effective June 2026. The DPDC tariff page can be opened directly from the Settings tab to verify the current rate. Update the flat rate field if the schedule changes.

## Accuracy

- **GPU power** (NVIDIA + AMD + Intel via LHM) — real hardware reading, ±2–5% accuracy.
- **CPU package power** (Intel RAPL / AMD equivalent) — real reading when run as admin, ±5%.
- **Without admin** — CPU falls back to `TDP × utilisation`, ±20–30% accuracy.
- **Motherboard, RAM, fans, monitor, drives** — fixed estimates (these typically don't vary much under load).
- **PSU efficiency** — fixed at 0.85 (multiply final reading by 1/0.85 to get wall draw).

For absolutely-accurate readings, plug a wall-socket power meter into your PC.

## License

MIT
