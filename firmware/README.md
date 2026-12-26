# House meter firmware

## Parts
- ESP32 DevKit (ESP32-WROOM-32)
- PZEM-004T v3.0, 100 A version with the split-core clamp (CT)
- 5 V USB power supply, jumper wires, an enclosure

Single-phase supply only.

## Wiring

**Mains (220 V) can kill. Have an electrician do this part, with the main switch
off.** The PZEM's live and neutral screw terminals connect to mains, so the
board must sit in a closed, insulating box.

- The clamp goes around the incoming **live** wire only, after the utility meter.
  Do not cut the wire.
- PZEM L and N go to live and neutral, through a small fuse.

Low-voltage side:

| PZEM | ESP32 |
|---|---|
| 5V | 5V (VIN) |
| GND | GND |
| TX | GPIO16 |
| RX | GPIO17 |

**Before connecting TX to GPIO16**, measure the PZEM's TX voltage while it is
powered. The ESP32's inputs take 3.3 V; if TX is higher, use a voltage divider
or a level shifter. Some boards also need the PZEM's RX resistor changed to
accept 3.3 V signals; if the readings never arrive, check that first.

## Flashing

    brew install arduino-cli
    arduino-cli config init
    arduino-cli config add board_manager.additional_urls https://espressif.github.io/arduino-esp32/package_esp32_index.json
    arduino-cli core update-index
    arduino-cli core install esp32:esp32
    arduino-cli lib install PZEM004Tv30 ArduinoJson

    cp firmware/meter/secrets.example.h firmware/meter/secrets.h   # then fill it in
    arduino-cli board list                                         # find the port
    arduino-cli compile --fqbn esp32:esp32:esp32 firmware/meter
    arduino-cli upload --fqbn esp32:esp32:esp32 -p PORT firmware/meter
    arduino-cli monitor -p PORT -c baudrate=115200

Flash it over USB **with the PZEM disconnected from mains**.

## Address
The serial monitor prints `Address for the app: ...` once the device is on WiFi.
Reserve that address for the device in your router, then enter it on the app's
Meter page. `http://ADDRESS/reading` in a browser shows what it sends; an error
there saying the PZEM is not answering means the wiring or mains power to it.

## What it keeps
Daily units for the last 62 days, saved at most once a minute. It needs internet
once after each power-up to learn the date; until then no day is recorded.
