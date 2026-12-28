# Decay model v5: same formula as v4, but it also learns from how far high satellites SANK.
# Uses PRACTICE satellites only. It never opens the v5 hidden files.
import numpy as np
import pandas as pd
from scipy.optimize import differential_evolution
import calculations
from model_v3 import sun_table, past_year_sun
from model_v4 import predict_v4, load, short_error, long_error

NAMES = ["log_k500", "drop_low", "drop_high", "size", "sun_strength"]
BOUNDS = [(0, 4), (0, 3), (0, 3), (0, 1.5), (-3, 3)]


def usable(d):                      # same input rule as the v4 test
    keep = ~np.isnan(d["sun"]) & (d["alt"] >= 150) & (d["alt"] <= 2000)
    return {key: value[keep] for key, value in d.items()}


def join(parts):
    return {key: np.concatenate([p[key] for p in parts]) for key in parts[0]}


def sink_guess(years_from, s):      # years_from = the model: height -> years to fall
    one_km = years_from(s["alt"]) - years_from(s["alt"] - 1)    # years to sink 1 km
    return s["years"] / np.maximum(one_km, 1e-6)


def sink_error(guess, real):        # typical (middle) miss, in percent
    return float(np.median(np.abs(guess - real) / real) * 100)


if __name__ == "__main__":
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
    real = s["sunk_km"].to_numpy(float)

    def scores(n):
        return (short_error(predict_v4(fell["alt"], fell["am"], fell["sun"], n), fell["years"]),
                long_error(predict_v4(up["alt"], up["am"], up["sun"], n), up["years"]),
                sink_error(sink_guess(lambda h: predict_v4(h, sink["am"], sink["sun"], n), sink), real))

    found = differential_evolution(lambda v: sum(scores(dict(zip(NAMES, v)))) / 3,
                                   BOUNDS, seed=1, popsize=40, tol=1e-8)
    v5 = dict(zip(NAMES, found.x))
    pd.DataFrame([v5]).to_csv("v5_numbers.csv", index=False)

    v4 = pd.read_csv("v4_numbers.csv").iloc[0]
    calculations.get_solar_flux = lambda: 84.0

    def old_years(h):
        return np.array([calculations.predict_decay_years(x, a) for x, a in zip(h, sink["am"])])

    print("PRACTICE results (lower is better)")
    print("Fell:", len(fell["years"]), " Still up:", len(up["years"]), " Sinking:", len(real))
    print(f"{'model':<6}{'fell':>8}{'still up':>11}{'sinking':>10}")
    for name, n in [("v4", v4), ("v5", v5)]:
        a, b, c = scores(n)
        print(f"{name:<6}{a:>7.1f}%{b:>10.1f}%{c:>9.1f}%")
    print(f"old model, sinking only: {sink_error(sink_guess(old_years, sink), real):.1f}%")
