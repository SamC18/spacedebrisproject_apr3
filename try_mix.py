# Practice only: v5 above 600 km, then v4 from 600 km down. No new numbers are fitted.
import numpy as np
import pandas as pd
from model_v3 import sun_table, past_year_sun
from model_v4 import predict_v4, load, short_error, long_error
from model_v5 import usable, join, sink_guess, sink_error

v4 = pd.read_csv("v4_numbers.csv").iloc[0]
v5 = pd.read_csv("v5_numbers.csv").iloc[0]


def predict_mix(alt, am, sun):
    top = np.maximum(alt, 600)
    above = predict_v4(top, am, sun, v5) - predict_v4(600, am, sun, v5)   # time to reach 600
    below = predict_v4(np.minimum(alt, 600), am, sun, v4)                 # time from there down
    return above + below


table = sun_table()
fell = join([usable(load(f, "years_left", table))
             for f in ["mixed_practice.csv", "mixed_hidden.csv", "short_hidden.csv"]])
up = join([usable(load(f, "years_at_least", table))
           for f in ["long_practice.csv", "long_hidden.csv"]])
s = pd.read_csv("sink_practice.csv")
s = s[s["height_then_km"].between(600, 800) & (s["sunk_km"] > 0)]
s = s.merge(pd.read_csv("long_practice.csv")[["Satcat", "target_date", "DryMass",
                                              "Length", "Diameter"]], on="Satcat")
sink = {"alt": s["height_then_km"].to_numpy(float),
        "am": (s["Length"] * s["Diameter"] / s["DryMass"]).to_numpy(float),
        "sun": np.array([past_year_sun(table, t) for t in s["target_date"]]),
        "years": s["years_between"].to_numpy(float)}
guess = sink_guess(lambda h: predict_mix(h, sink["am"], sink["sun"]), sink)

print("PRACTICE, the mix (lower is better)")
print(f"fell    : {short_error(predict_mix(fell['alt'], fell['am'], fell['sun']), fell['years']):.1f}%")
print(f"still up: {long_error(predict_mix(up['alt'], up['am'], up['sun']), up['years']):.1f}%")
print(f"sinking : {sink_error(guess, s['sunk_km'].to_numpy(float)):.1f}%")
