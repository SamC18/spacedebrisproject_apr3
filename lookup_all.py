import requests
import getpass
import time
import pandas as pd

LIMIT = None      # test on the first 5 satellites. Change to None to do all 139.
PAUSE = 3      # seconds to wait between requests (Space-Track limits how fast we can ask)
WINDOW = 30    # accept an orbit record within 30 days of the 5-year point

sats = pd.read_csv("candidates_139.csv")
if LIMIT:
    sats = sats.head(LIMIT)

# Log in (the password is hidden as you type)
user = input("Space-Track username: ")
password = input("Space-Track password: ")
session = requests.Session()
login = session.post("https://www.space-track.org/ajaxauth/login",
                     data={"identity": user, "password": password})
if "Fail" in login.text:
    print("Login failed. Check your username and password.")
    raise SystemExit


def band(altitude):
    if altitude < 400:
        return "low"
    if altitude < 600:
        return "medium"
    if altitude <= 800:
        return "high"
    return "over 800"


results = []
for _, s in sats.iterrows():
    name = s["Name"]
    norad = str(s["Satcat"]).strip()
    out = {"Name": name, "Satcat": norad, "DDate": s["DDate"],
           "date_uncertain": "?" in str(s["DDate"])}

    # Rule 3: skip satellites with no catalog number
    if not norad.isdigit():
        out["status"] = "skipped: no catalog number"
        results.append(out)
        print(name, "-> skipped (no catalog number)")
        continue

    # Rule 3: skip satellites without a full reentry date
    text = str(s["DDate"]).replace("?", "").strip()
    try:
        reentry = pd.to_datetime(" ".join(text.split()[:3]), format="%Y %b %d")
    except Exception:
        out["status"] = "skipped: no full reentry date"
        results.append(out)
        print(name, "-> skipped (no full reentry date)")
        continue

    # The date exactly 5 years before reentry, and a 30-day window around it
    target = reentry - pd.DateOffset(years=5)
    start = (target - pd.Timedelta(days=WINDOW)).strftime("%Y-%m-%d")
    end = (target + pd.Timedelta(days=WINDOW)).strftime("%Y-%m-%d")
    out["target_date"] = target.strftime("%Y-%m-%d")

    url = ("https://www.space-track.org/basicspacedata/query/class/gp_history/"
           f"NORAD_CAT_ID/{norad}/EPOCH/{start}--{end}/"
           "orderby/EPOCH%20asc/format/json")
    try:
        rows = session.get(url).json()
    except Exception:
        rows = None

    if not isinstance(rows, list) or len(rows) == 0:
        # Rule 2: no record within 30 days -> dropped
        out["status"] = "dropped: no orbit record within 30 days"
        print(name, "-> no record")
    else:
        # Rule 2: use the record closest to the 5-year point
        best = min(rows, key=lambda r: abs(pd.to_datetime(r["EPOCH"]) - target))
        low_pt = float(best["PERIAPSIS"])
        high_pt = float(best["APOAPSIS"])
        mean_alt = (low_pt + high_pt) / 2      # Rule 1: average of lowest and highest
        days_off = (pd.to_datetime(best["EPOCH"]) - target).total_seconds() / 86400
        out.update({"epoch_found": best["EPOCH"], "days_off": round(days_off, 1),
                    "periapsis_km": low_pt, "apoapsis_km": high_pt,
                    "mean_altitude_km": round(mean_alt, 1),
                    "band": band(mean_alt), "status": "ok"})
        print(name, "->", round(mean_alt), "km", band(mean_alt))

    results.append(out)
    time.sleep(PAUSE)

table = pd.DataFrame(results)
table.to_csv("lookup_results.csv", index=False)
print()
print(table["status"].value_counts())
if "band" in table:
    print(table["band"].value_counts())