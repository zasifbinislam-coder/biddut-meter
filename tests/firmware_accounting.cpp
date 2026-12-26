// Checks the device's daily totals on the computer, without the hardware:
//   c++ -std=c++17 -o /tmp/acc tests/firmware_accounting.cpp && /tmp/acc
#include <cassert>
#include <cmath>
#include <cstdio>
#include "../firmware/meter/accounting.h"

static bool near(float a, float b) { return std::fabs(a - b) < 0.001f; }

int main() {
  MeterState s = emptyState();

  // The first reading only sets the baseline: the register's past is not today's.
  account(s, 500.0f, 20261227, false);
  assert(s.count == 0);

  account(s, 501.0f, 20261227, false);
  account(s, 501.5f, 20261227, true);
  assert(s.count == 1 && near(s.days[0].kwh, 1.5f) && near(s.days[0].peak_kwh, 0.5f));
  assert(!account(s, 501.5f, 20261227, false));   // nothing new, nothing to save

  // Power cut: restart from the last saved copy. Nothing is counted twice.
  MeterState saved = s;
  account(s, 502.0f, 20261227, false);
  s = saved;
  account(s, 502.5f, 20261227, false);
  assert(near(s.days[0].kwh, 2.5f));

  // A register reset takes the new value as the baseline.
  account(s, 0.2f, 20261227, false);
  assert(near(s.days[0].kwh, 2.5f));
  account(s, 0.7f, 20261228, false);
  assert(s.count == 2 && s.days[1].date == 20261228 && near(s.days[1].kwh, 0.5f));

  // Only the last 62 days are kept.
  float total = 0.7f;
  for (uint32_t d = 1; d <= 70; d++) account(s, total += 1.0f, 20270000 + d, false);
  assert(s.count == KEEP_DAYS && s.days[0].date == 20270009 && s.days[KEEP_DAYS - 1].date == 20270070);

  std::puts("accounting ok");
}
