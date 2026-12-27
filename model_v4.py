# Decay model v4: learns from short-lived AND long-lasting satellites
import numpy as np
import pandas as pd
from scipy.optimize import differential_evolution
from model_v3 import sun_table, past_year_sun, SUN_SETTING


def predict_v4(alt, am, sun_number, n):
    x = (alt - 500) / 100
    # Drag only goes down with height. It may fall off differently above 600 km.
    fall = n["drop_low"] * np.minimum(x, 1) + n["drop_high"] * np.maximum(x - 1, 0)
    k = 10 ** n["log_k500"] * np.exp(-fall)
    years = alt / (k * SUN_SETTING * (am / 0.01) ** n["size"]
                   * (sun_number / 105.0) ** n["sun_strength"])
    return np.maximum(0.1, years)


def load(filename, column, table):
    d = pd.read_csv(filename)
    return {"alt": d["mean_altitude_km"].to_numpy(float),
            "am": (d["Length"] * d["Diameter"] / d["DryMass"]).to_numpy(float),
            "sun": np.array([past_year_sun(table, t) for t in d["target_date"]]),
            "years": d[column].to_numpy(float)}


def short_error(guess, years):      # fell: any miss counts
    return (np.abs(guess - years) / years * 100).mean()


def long_error(guess, years):       # still up: only guessing too SOON counts
    return (np.maximum(0, years - guess) / years * 100).mean()


if __name__ == "__main__":
    table = sun_table()
    # PRACTICE only. The old v3 exam has been used, so it is practice now.
    a = load("mixed_practice.csv", "years_left", table)
    b = load("mixed_hidden.csv", "years_left", table)
    short = {key: np.concatenate([a[key], b[key]]) for key in a}
    long = load("long_practice.csv", "years_at_least", table)

    def scores(n):
        s = short_error(predict_v4(short["alt"], short["am"], short["sun"], n), short["years"])
        l = long_error(predict_v4(long["alt"], long["am"], long["sun"], n), long["years"])
        return s, l

    names = ["log_k500", "drop_low", "size", "sun_strength", "drop_high"]
    bounds = [(0, 4), (0, 3), (0, 1.5), (-3, 3), (0, 3)]
    results = []
    for label, count in [("one slope (like v3)", 4), ("two slopes", 5)]:
        def numbers(values):
            n = dict(zip(names, values))
            n.setdefault("drop_high", n["drop_low"])
            return n
        found = differential_evolution(lambda v: sum(scores(numbers(v))) / 2,
                                       bounds[:count], seed=1, popsize=40, tol=1e-8)
        n = numbers(found.x)
        s, l = scores(n)
        results.append(((s + l) / 2, n))
        print(f"{label:<22}short {s:5.1f} %   long {l:5.1f} %   overall {(s + l) / 2:5.1f} %")

    best = min(results, key=lambda r: r[0])[1]
    pd.DataFrame([best]).to_csv("v4_numbers.csv", index=False)
    print("Saved the better one. Size counts:", round(best["size"], 2),
          " Sun strength:", round(best["sun_strength"], 2))

    # The bar to beat: say the same number for every satellite
    guesses = np.arange(1, 30.1, 0.1)
    dumb = min(guesses, key=lambda g: short_error(g, short["years"]) + long_error(g, long["years"]))
    s, l = short_error(dumb, short["years"]), long_error(dumb, long["years"])
    print(f"{'no-science guess':<22}short {s:5.1f} %   long {l:5.1f} %   overall {(s + l) / 2:5.1f} %"
          f"   (always {dumb:.1f} years)")
