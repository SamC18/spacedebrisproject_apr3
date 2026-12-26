# The final exam for v3, on the HIDDEN satellites. Run ONCE.
# Pass rule, set before testing: v3 must have a lower ALL error
# than the old model, v2, and the no-science guess.
import os
import pandas as pd
import calculations
from model_v2 import predict_v2
from model_v3 import sun_table, past_year_sun, predict_v3

if os.path.exists("final_results_v3.csv"):
    raise SystemExit("The final test was already run. See final_results_v3.csv.")

sats = pd.read_csv("mixed_hidden.csv")
n = pd.read_csv("v3_numbers.csv").iloc[0]          # locked v3 numbers
table = sun_table()

rows = []
for _, s in sats.iterrows():
    alt = s["mean_altitude_km"]
    area = s["Length"] * s["Diameter"]
    sun_number = past_year_sun(table, s["target_date"])   # past year only
    calculations.get_solar_flux = lambda: 84.0
    old = calculations.predict_decay_years(alt, area / s["DryMass"])
    v2 = predict_v2(alt, s["DryMass"], area, sun_number)
    v3 = predict_v3(alt, area / s["DryMass"], sun_number,
                    n["k500"], n["drop"], n["size"], n["sun_strength"])
    rows.append({"Name": s["Name"], "years_left": s["years_left"],
                 "old": old, "v2": round(v2, 2), "v3": round(float(v3), 2),
                 "no-science": 2.0})          # chosen on practice, not here

r = pd.DataFrame(rows)
r.to_csv("final_results_v3.csv", index=False)

print("Hidden satellites:", len(r))
print(f"{'group':<10}{'old':>9}{'v2':>9}{'v3':>9}{'no-science':>13}")
for name, g in [("ALL", r)] + [(f"{y} years", r[r['years_left'] == y]) for y in [2, 5, 8]]:
    line = f"{name:<10}"
    for model, width in [("old", 8), ("v2", 8), ("v3", 8), ("no-science", 12)]:
        e = (abs(g[model] - g["years_left"]) / g["years_left"] * 100).mean()
        line += f"{e:>{width}.1f}%"
    print(line, f"  ({len(g)} satellites)")
