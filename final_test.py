# The final exam: old model vs v2 on the HIDDEN satellites. Run once.
import os
import pandas as pd
import requests
import calculations
from model_v2 import predict_v2

if os.path.exists("final_results.csv"):
    raise SystemExit("The final test was already run. See final_results.csv.")

hidden = pd.read_csv("hidden.csv", dtype=str)
details = pd.read_csv("candidates_139.csv", dtype=str)
sats = hidden.merge(details[["Satcat", "DryMass", "Length", "Diameter"]], on="Satcat")

# Stop before testing if any satellite went missing
if len(sats) != len(hidden):
    raise SystemExit("Some satellites did not match. Nothing was tested.")

# Monthly Sun numbers from NOAA, same as sun.py
url = "https://services.swpc.noaa.gov/json/solar-cycle/observed-solar-cycle-indices.json"
sun = pd.DataFrame(requests.get(url, timeout=30).json())
sun["month"] = pd.to_datetime(sun["time-tag"], format="%Y-%m")
sun = sun[sun["f10.7"] > 0]

rows = []
for _, s in sats.iterrows():
    altitude = float(s["mean_altitude_km"])
    mass = float(s["DryMass"])
    area = float(s["Length"]) * float(s["Diameter"])

    start = pd.to_datetime(s["target_date"])
    end = start + pd.DateOffset(years=5)
    months = sun[(sun["month"] >= start) & (sun["month"] < end)]
    sun_number = round(months["f10.7"].mean(), 1)

    # Old model, exactly as in your first test
    calculations.get_solar_flux = lambda: 84.0
    old = calculations.predict_decay_years(altitude, area / mass)
    new = predict_v2(altitude, mass, area, sun_number)

    rows.append({"Name": s["Name"], "Satcat": s["Satcat"], "sun_number": sun_number,
                 "old_years": old, "v2_years": round(new, 2),
                 "old_error_pct": round(abs(old - 5) / 5 * 100, 1),
                 "v2_error_pct": round(abs(new - 5) / 5 * 100, 1)})

results = pd.DataFrame(rows)
results.to_csv("final_results.csv", index=False)

print("Hidden satellites:", len(results))
print("Old model average error:", round(results["old_error_pct"].mean(), 1), "%")
print("v2 average error:       ", round(results["v2_error_pct"].mean(), 1), "%")
print("v2 was closer on:", (results["v2_error_pct"] < results["old_error_pct"]).sum(), "satellites")
