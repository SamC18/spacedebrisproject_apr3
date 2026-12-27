# The final exam for v4, with broken inputs removed. v4 itself is unchanged.
# The first run failed: some satellites had no Sun data or an orbit outside 150-2000 km.
# Pass rule, set before testing:
#   1. v4 has a lower OVERALL error than the old model, v3 and the no-science guess
#   2. on satellites that fell, v4 is not worse than the no-science guess
import os
import numpy as np
import pandas as pd
import calculations
from model_v3 import sun_table, past_year_sun, predict_v3
from model_v4 import predict_v4, load, short_error, long_error

if os.path.exists("final_results_v4_fixed.csv"):
    raise SystemExit("The final test was already run. See final_results_v4_fixed.csv.")

table = sun_table()


def valid(filename, column):
    d = load(filename, column, table)
    keep = ~np.isnan(d["sun"]) & (d["alt"] >= 150) & (d["alt"] <= 2000)
    print(filename, "- removed", int((~keep).sum()), "broken inputs")
    return {key: value[keep] for key, value in d.items()}


short = valid("short_hidden.csv", "years_left")             # fell
long = valid("long_hidden.csv", "years_at_least")           # still up
n3 = pd.read_csv("v3_numbers.csv").iloc[0]
n4 = pd.read_csv("v4_numbers.csv").iloc[0]
calculations.get_solar_flux = lambda: 84.0


def guesses(d):
    return {
        "old": np.array([calculations.predict_decay_years(h, a) for h, a in zip(d["alt"], d["am"])]),
        "v3": predict_v3(d["alt"], d["am"], d["sun"], n3["k500"], n3["drop"],
                         n3["size"], n3["sun_strength"]),
        "v4": predict_v4(d["alt"], d["am"], d["sun"], n4),
        "no-science": np.full(len(d["alt"]), 2.0),          # chosen on practice
    }


s, l = guesses(short), guesses(long)
rows = []
print("Fell:", len(short["years"]), "  Still up:", len(long["years"]))
print(f"{'model':<12}{'fell':>9}{'still up':>11}{'overall':>10}")
for name in ["old", "v3", "v4", "no-science"]:
    a = short_error(s[name], short["years"])
    b = long_error(l[name], long["years"])
    rows.append({"model": name, "fell": a, "still_up": b, "overall": (a + b) / 2})
    print(f"{name:<12}{a:>8.1f}%{b:>10.1f}%{(a + b) / 2:>9.1f}%")

r = pd.DataFrame(rows).set_index("model")
passed = (r.loc["v4", "overall"] < r.drop("v4")["overall"].min()
          and r.loc["v4", "fell"] <= r.loc["no-science", "fell"])
print("v4 PASSED" if passed else "v4 did NOT pass")
r.to_csv("final_results_v4_fixed.csv")

# Extra check, not part of the score: Envisat from 2012 (still in orbit)
envisat = predict_v4(790, 25.0 / 8211, past_year_sun(table, "2012-01-01"), n4)
print("Envisat: v4 says", round(float(envisat), 1), "years from 2012 (it has lasted 14+)")
