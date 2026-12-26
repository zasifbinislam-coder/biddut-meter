// Biddut Meter house meter: ESP32 + PZEM-004T v3.
// Serves GET /reading on port 80, read only. See ../README.md for wiring.
#include <ArduinoJson.h>
#include <PZEM004Tv30.h>
#include <Preferences.h>
#include <WebServer.h>
#include <WiFi.h>
#include <time.h>

#include "accounting.h"
#include "secrets.h"

const int PZEM_RX = 16;   // ESP32 pin that receives from the PZEM's TX
const int PZEM_TX = 17;
const uint32_t READ_EVERY_MS = 2000;
const uint32_t SAVE_EVERY_MS = 60000;   // limits flash wear

PZEM004Tv30 pzem(Serial2, PZEM_RX, PZEM_TX);
WebServer server(80);
Preferences prefs;
MeterState state;

bool ok = false;   // did the last PZEM read work?
float volts, amps, watts, total;
bool unsaved = false;
uint32_t lastRead = 0, lastSave = 0;

void readMeter() {
  float v = pzem.voltage(), a = pzem.current(), w = pzem.power(), e = pzem.energy();
  ok = !(isnan(v) || isnan(a) || isnan(w) || isnan(e));
  if (!ok) return;
  volts = v, amps = a, watts = w, total = e;

  // No day is recorded until the time is known. The rise is not lost: it goes
  // to the day it is first seen.
  struct tm now;
  if (!getLocalTime(&now, 0) || now.tm_year + 1900 < 2024) return;
  uint32_t date = (now.tm_year + 1900) * 10000 + (now.tm_mon + 1) * 100 + now.tm_mday;
  bool peak = now.tm_hour >= 17 && now.tm_hour < 23;
  if (account(state, e, date, peak)) unsaved = true;
}

void handleReading() {
  if (!ok) {
    server.send(503, "application/json", "{\"error\":\"PZEM not answering\"}");
    return;
  }
  JsonDocument doc;
  doc["v"] = volts;
  doc["a"] = amps;
  doc["w"] = watts;
  doc["total_kwh"] = total;
  JsonObject days = doc["days"].to<JsonObject>();
  for (uint32_t i = 0; i < state.count; i++) {
    const Day &d = state.days[i];
    char key[16];
    snprintf(key, sizeof key, "%04u-%02u-%02u", (unsigned)(d.date / 10000),
             (unsigned)(d.date / 100 % 100), (unsigned)(d.date % 100));
    JsonObject day = days[key].to<JsonObject>();
    day["kwh"] = d.kwh;
    day["peak_kwh"] = d.peak_kwh;
  }
  String body;
  serializeJson(doc, body);
  server.send(200, "application/json", body);
}

void setup() {
  Serial.begin(115200);
  prefs.begin("meter");
  if (prefs.getBytes("state", &state, sizeof state) != sizeof state ||
      state.magic != STATE_MAGIC || state.count > KEEP_DAYS) {
    state = emptyState();
  }
  WiFi.mode(WIFI_STA);
  WiFi.setAutoReconnect(true);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  configTime(6 * 3600, 0, "pool.ntp.org");   // Bangladesh, no daylight saving
  server.on("/reading", HTTP_GET, handleReading);
  server.begin();
}

void loop() {
  server.handleClient();

  static bool announced = false;
  if (!announced && WiFi.status() == WL_CONNECTED) {
    Serial.print("Address for the app: ");
    Serial.println(WiFi.localIP());
    announced = true;
  }

  if (millis() - lastRead >= READ_EVERY_MS) {
    lastRead = millis();
    readMeter();
  }
  if (unsaved && millis() - lastSave >= SAVE_EVERY_MS) {
    lastSave = millis();
    unsaved = prefs.putBytes("state", &state, sizeof state) != sizeof state;
  }
  delay(2);
}
