# The final exam for v5. Run ONCE. The rule is in v5_rule.txt.
# v5 = v5 numbers above 600 km, then v4 numbers from 600 km down (same as try_mix.py).
# Decided before running: a high satellite that did not sink (0 km or less) cannot be
# scored as a percent, so it is left out, for every model.
import os
import numpy as np
import pandas as pd
import calculations
from model_v3 import sun_table, past_year_sun
from model_v4 import predict_v4, load, short_error
from model_v5 import usable, sink_guess, sink_error

if os.path.exists("final_results_v5.csv"):
    raise SystemExit("The final test was already run. See final_results_v5.csv.")

v4 = pd.read_csv("v4_numbers.csv").iloc[0]
v5 = pd.read_csv("v5_numbers.csv").iloc[0]
calculations.get_solar_flux = lambda: 84.0
table = sun_table()


def old(alt, am, sun):
    return np.array([calculations.predict_decay_years(h, a)
                     for h, a in zip(np.broadcast_to(alt, am.shape), am)])


def new4(alt, am, sun):
    return predict_v4(alt, am, sun, v4)


def new5(alt, am, sun):
    above = (predict_v4(np.maximum(alt, 600), am, sun, v5)
             - predict_v4(600, am, sun, v5))
    return above + predict_v4(np.minimum(alt, 600), am, sun, v4)


def backup(alt, am, sun):           # for information only, not part of the rule
    return np.where(alt <= 600, new4(alt, am, sun), old(alt, am, sun))


fell = usable(load("v5_hidden_fell.csv", "years_left", table))

h = pd.read_csv("v5_hidden_high.csv")
h = h[h["mean_altitude_km"] - h["height_now_km"] > 0]
high = {"alt": h["mean_altitude_km"].to_numpy(float),
        "am": (h["Length"] * h["Diameter"] / h["DryMass"]).to_numpy(float),
        "sun": np.array([past_year_sun(table, t) for t in h["target_date"]]),
        "years": h["years_between"].to_numpy(float)}
real = high["alt"] - h["height_now_km"].to_numpy(float)
keep = ~np.isnan(high["sun"])
high = {key: value[keep] for key, value in high.items()}
real = real[keep]

rows = []
print("Fell:", len(fell["years"]), "  High (sinking):", len(real))
print(f"{'model':<8}{'sinking':>10}{'fell':>9}")
for name, model in [("old", old), ("v4", new4), ("v5", new5), ("backup", backup)]:
    speed_model = old if name == "backup" else model      # backup uses old above 600
    guess = sink_guess(lambda x: speed_model(x, high["am"], high["sun"]), high)
    a = sink_error(guess, real)
    b = short_error(model(fell["alt"], fell["am"], fell["sun"]), fell["years"])
    rows.append({"model": name, "sinking": a, "fell": b})
    print(f"{name:<8}{a:>9.1f}%{b:>8.1f}%")

r = pd.DataFrame(rows).set_index("model")
one = r.loc["v5", "sinking"] < min(r.loc["v4", "sinking"], r.loc["old", "sinking"])
two = r.loc["v5", "fell"] <= r.loc["v4", "fell"]
print("Rule 1 (high):", "PASS" if one else "FAIL")
print("Rule 2 (fallen):", "PASS" if two else "FAIL")
print("v5 PASSED" if one and two else "v5 did NOT pass")
r.to_csv("final_results_v5.csv")
