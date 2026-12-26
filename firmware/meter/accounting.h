// Turns the PZEM's ever-growing energy register into daily totals.
// No Arduino code here, so tests/firmware_accounting.cpp can run it.
#pragma once
#include <stdint.h>
#include <string.h>

const uint32_t KEEP_DAYS = 62;
const uint32_t STATE_MAGIC = 0x424D5431;   // "BMT1"

struct Day {
  uint32_t date;   // yyyymmdd
  float kwh;
  float peak_kwh;  // the part used 17:00 to 23:00
};

// Saved to flash as one block, so the register value and the days always match.
struct MeterState {
  uint32_t magic;
  uint32_t has_total;
  float last_total;
  uint32_t count;
  Day days[KEEP_DAYS];
};

inline MeterState emptyState() {
  MeterState s;
  memset(&s, 0, sizeof s);
  s.magic = STATE_MAGIC;
  return s;
}

// Returns true if anything changed.
inline bool account(MeterState &s, float total_kwh, uint32_t date, bool peak) {
  if (!s.has_total || total_kwh < s.last_total) {   // first run, or register reset
    s.has_total = 1;
    s.last_total = total_kwh;
    return true;
  }
  float rise = total_kwh - s.last_total;
  if (rise <= 0) return false;
  if (s.count == 0 || s.days[s.count - 1].date != date) {
    if (s.count == KEEP_DAYS) {
      memmove(s.days, s.days + 1, (KEEP_DAYS - 1) * sizeof(Day));
      s.count--;
    }
    s.days[s.count++] = Day{date, 0, 0};
  }
  s.days[s.count - 1].kwh += rise;
  if (peak) s.days[s.count - 1].peak_kwh += rise;
  s.last_total = total_kwh;
  return true;
}
