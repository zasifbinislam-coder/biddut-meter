// Monthly bill maths. Keep in step with ../../electricity.py and house.py;
// tests/calc_test.js fails when they drift apart.
(function (root) {
  const SLABS = [[75, 5.26], [200, 8.50], [300, 9.10], [400, 9.62], [600, 15.01], [Infinity, 17.35]];
  const LIFELINE_LIMIT = 50, LIFELINE_RATE = 4.63, COMMERCIAL_RATE = 15.36, VAT = 0.05;
  const PRESETS = {
 "Ceiling fan": 75,
 "Pedestal / standing fan": 60,
 "Table fan": 50,
 "Exhaust fan": 35,
 "AC 1.0 Ton (inverter)": 800,
 "AC 1.0 Ton (non-inverter)": 1100,
 "AC 1.5 Ton (inverter)": 1200,
 "AC 1.5 Ton (non-inverter)": 1600,
 "AC 2.0 Ton (inverter)": 1600,
 "AC 2.0 Ton (non-inverter)": 2200,
 "LED bulb 9 W": 9,
 "LED bulb 12 W": 12,
 "LED bulb 15 W": 15,
 "LED bulb 20 W": 20,
 "CFL bulb": 23,
 "Tube light (LED 18W)": 18,
 "Tube light (fluorescent 40W)": 40,
 "Incandescent bulb 60 W": 60,
 "Incandescent bulb 100 W": 100,
 "Refrigerator (small, < 250 L)": 55,
 "Refrigerator (medium, 250-400 L)": 80,
 "Refrigerator (large, > 400 L)": 120,
 "Deep freezer": 150,
 "Smart TV 32\"": 50,
 "Smart TV 40\"": 70,
 "Smart TV 43\"": 80,
 "Smart TV 50\"": 100,
 "Smart TV 55\"": 120,
 "Smart TV 65\"": 150,
 "Set-top box": 20,
 "Sound system / home theatre": 50,
 "Microwave": 1000,
 "Rice cooker": 700,
 "Electric kettle": 1500,
 "Toaster": 800,
 "Blender": 350,
 "Electric oven": 1500,
 "Washing machine (top load)": 450,
 "Washing machine (front load)": 700,
 "Electric iron": 1100,
 "Hair dryer": 1500,
 "Geyser / water heater": 2000,
 "Water pump 0.5 HP": 375,
 "Water pump 1.0 HP": 750,
 "Air cooler": 200,
 "Wi-Fi router": 10,
 "Phone charger": 5,
 "Laptop": 60,
 "Desktop PC (full system)": 250,
 "Printer (idle)": 10,
 "Printer (printing)": 350,
 "Electric heater": 2000,
 "Sewing machine": 100,
 "Vacuum cleaner": 1400,
 "Custom": 100
};

  const num = (v) => Math.max(Number(v) || 0, 0);

  function monthlyKwh(items) {
    return items.reduce((sum, a) =>
      sum + num(a.watts) * num(a.qty) * Math.min(num(a.hours), 24) * 30 / 1000, 0);
  }

  function bill(kwh, connection) {
    let lines = [];
    if (connection === 'commercial') {
      lines = [{ units: kwh, rate: COMMERCIAL_RATE }];
    } else if (kwh <= LIFELINE_LIMIT) {
      lines = [{ units: kwh, rate: LIFELINE_RATE }];
    } else {
      let prev = 0;
      for (const [upper, rate] of SLABS) {
        const units = Math.min(kwh, upper) - prev;
        if (units <= 0) break;
        lines.push({ units, rate });
        prev = upper;
      }
    }
    const energy = lines.reduce((s, l) => s + l.units * l.rate, 0);
    return { lines, energy, vat: energy * VAT, total: energy * (1 + VAT) };
  }

  const api = { PRESETS, monthlyKwh, bill };
  if (typeof module !== 'undefined') module.exports = api;
  else root.calc = api;
})(this);
