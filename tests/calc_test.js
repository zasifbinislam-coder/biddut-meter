// The APK's calculator must agree with the desktop app's Python tariff.
const assert = require('assert');
const { execFileSync } = require('child_process');
const path = require('path');
const calc = require('../android/assets/calc.js');

const root = path.resolve(__dirname, '..');
const units = [0, 1, 50, 50.5, 75, 76, 200, 300, 400, 600, 601, 1200];
const py = JSON.parse(execFileSync('python3', ['-c', `
import json, os, sys, tempfile
os.environ["HOME"] = os.environ["LOCALAPPDATA"] = tempfile.mkdtemp()
sys.path.insert(0, ${JSON.stringify(root)})
import electricity as e, house
print(json.dumps({
  "res": [e._slab_cost(k) * 1.05 for k in ${JSON.stringify(units)}],
  "com": [k * e.COMMERCIAL_RATE * 1.05 for k in ${JSON.stringify(units)}],
  "presets": house.APPLIANCE_PRESETS}))
`]));
const close = (a, b) => assert(Math.abs(a - b) < 1e-6, `${a} != ${b}`);
units.forEach((k, i) => {
  close(calc.bill(k, 'residential').total, py.res[i]);
  close(calc.bill(k, 'commercial').total, py.com[i]);
  const b = calc.bill(k, 'residential');
  close(b.lines.reduce((s, l) => s + l.units, 0), k);
  close(b.energy + b.vat, b.total);
});
assert.deepStrictEqual(calc.PRESETS, py.presets);
close(calc.monthlyKwh([{ watts: 75, qty: 4, hours: 20 }]), 180);
// Junk from the form counts as zero, and a day has 24 hours
close(calc.monthlyKwh([{ watts: '', qty: 2, hours: 5 }, { watts: -5, qty: 1, hours: 1 }]), 0);
close(calc.monthlyKwh([{ watts: 1000, qty: 1, hours: 99 }]), 720);
console.log('calc test passed');
