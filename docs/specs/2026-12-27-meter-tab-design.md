# Meter tab: whole-house readings in the desktop app

## Why
The app tracks the PC and estimates the house from a list of appliances. With a
sensor on the incoming line, it can show what the house actually uses, in units
and Taka. First user: the owner's own house. Size: small.

## Goals
- A "Meter" page in the desktop app (Windows and macOS): watts now, voltage,
  current, units and Taka for today and this month.
- Days when the computer was off are still counted.
- The app side can be built and tried before the hardware arrives.

## Not in this version
Switching anything on or off, viewing from outside the home, a server, the
Android app, more than one meter, three-phase supply, a custom PCB.

## Approaches
- **ESP32 + PZEM-004T, read by the app over home WiFi (chosen).** No server or
  running cost. Only works on the same network.
- Own server (MQTT and a database). Works from anywhere; more to build and run.
- Ready-made Tuya device. Quickest; readings go through Tuya's cloud.

## Device
- ESP32 DevKit with a PZEM-004T v3 (100 A, clamp CT). Single phase.
- Mains wiring is done by an electrician. Check the PZEM serial line voltage
  against the ESP32's 3.3 V inputs before connecting.
- Serves `GET /reading` on port 80, read only:

      {"v": 221.4, "a": 3.2, "w": 640, "total_kwh": 123.45,
       "days": {"2026-12-27": {"kwh": 4.2, "peak_kwh": 1.1}}}

- It keeps the daily totals itself (last 62 days, saved in flash), using
  internet time in Bangladesh time. Peak is 17:00 to 23:00. It records no day
  until it knows the time.
- WiFi name and password live in a header file that git ignores.

## App
- The user enters the device's address once. A background thread reads it every
  5 seconds, whether or not the page is open.
- Daily totals from the device are merged into `meter.json` in the app's data
  folder; for a date already stored, the larger figure wins.
- Taka uses the tariff already set in the app. In slab mode the house's own
  month total is priced from the first unit (no baseline added). Commercial
  time-of-use uses the peak split. Fixed charges are left out, so it is labelled
  an estimate.
- If the device does not answer, the page says so, keeps the saved totals and
  shows no live figures.
- `tools/fake_meter.py` serves made-up readings for trying the app.

## Limits
- Anyone on the same WiFi can read the figures.
- If the router gives the device a new address, it has to be entered again, so
  reserve the address in the router.
- Nothing is counted while the device itself is unpowered.

## Left to the builder
Page layout, firmware libraries, file and function names.
