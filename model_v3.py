# Decay model v3 (ideas B + C). Fitted on the mixed PRACTICE satellites only.
import numpy as np
import pandas as pd
import requests

SUN_SETTING = 1.65 * (1.0 + (84 - 150.0) / 200.0 * 0.5)


def sun_table():
    url = "https://services.swpc.noaa.gov/json/solar-cycle/observed-solar-cycle-indices.json"
    sun = pd.DataFrame(requests.get(url, timeout=30).json())
    sun["month"] = pd.to_datetime(sun["time-tag"], format="%Y-%m")
    return sun[sun["f10.7"] > 0]


def past_year_sun(sun, start_date):
    day = pd.to_datetime(start_date)
    months = sun[(sun["month"] >= day - pd.DateOffset(years=1)) & (sun["month"] < day)]
    return months["f10.7"].mean()


def predict_v3(alt, am, sun_number, k500, drop, size, sun_strength):
    k = k500 * np.exp(-drop * (alt - 500) / 100)        # drag only goes down with height
    years = alt / (k * SUN_SETTING * (am / 0.01) ** size
                   * (sun_number / 105.0) ** sun_strength)
    return np.maximum(0.1, years)


if __name__ == "__main__":
    r = pd.read_csv("mixed_practice.csv")               # never opens the hidden file
    alt = r["mean_altitude_km"].to_numpy(float)
    am = (r["Length"] * r["Diameter"] / r["DryMass"]).to_numpy(float)
    true = r["years_left"].to_numpy(float)
    table = sun_table()
    sun = np.array([past_year_sun(table, d) for d in r["target_date"]])

    best = (1e18,)
    k_choices = np.geomspace(1, 10000, 300)[:, None]
    for drop in np.linspace(0, 3, 101):
        for size in np.linspace(0, 1.5, 31):
            for s in np.linspace(-3, 3, 31):
                guess = predict_v3(alt, am, sun, k_choices, drop, size, s)
                errors = (np.abs(guess - true) / true * 100).mean(axis=1)
                i = errors.argmin()
                if errors[i] < best[0]:
                    best = (errors[i], k_choices[i, 0], drop, size, s)

    error, k500, drop, size, s = best
    pd.DataFrame([{"k500": k500, "drop": drop, "size": size,
                   "sun_strength": s}]).to_csv("v3_numbers.csv", index=False)
    print("Satellites:", len(r))
    print(f"v3 practice error: {error:.1f} %")
    print(f"Drag number at 500 km: {k500:.1f}")
    print(f"Drop per 100 km higher: {(1 - np.exp(-drop)) * 100:.0f} %")
    print(f"Size counts: {size:.2f}  (1.00 = full)")
    print(f"Sun strength: {s:.1f}  (above 0 = active Sun means falls sooner)")
