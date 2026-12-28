# Decay model v5, the official model for the app. Same formulas and numbers as
# final_test_v5.py: v5 numbers above 600 km, then v4 numbers from 600 km down.
# Every answer is an ESTIMATE. Above 800 km it has not been checked well.
import csv
import math
import os
import time

import requests

SUN_URL = "https://services.swpc.noaa.gov/json/solar-cycle/observed-solar-cycle-indices.json"
SUN_SETTING = 1.65 * (1.0 + (84 - 150.0) / 200.0 * 0.5)
MAX_YEARS = 999.0            # shown when the model would say "practically forever"

def _read(name):
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), name)) as f:
        return {key: float(value) for key, value in next(csv.DictReader(f)).items()}


V4 = _read("v4_numbers.csv")
V5 = _read("v5_numbers.csv")

_sun = {"value": None, "time": 0.0}


def past_year_sun():
    """Average F10.7 (Sun activity) over the past 12 months, from NOAA."""
    if _sun["value"] and time.time() - _sun["time"] < 6 * 3600:
        return _sun["value"]
    try:
        rows = requests.get(SUN_URL, timeout=20).json()
        today = time.gmtime()
        start = f"{today.tm_year - 1:04d}-{today.tm_mon:02d}"
        values = [float(r["f10.7"]) for r in rows
                  if r["time-tag"] > start and float(r["f10.7"]) > 0]
        _sun.update(value=sum(values) / len(values), time=time.time())
    except Exception as e:
        if not _sun["value"]:        # never make up a Sun number
            raise RuntimeError(f"Could not get Sun data from NOAA: {e}")
    return _sun["value"]


def _years(altitude_km, area_to_mass, sun_number, n):
    x = (altitude_km - 500) / 100
    fall = n["drop_low"] * min(x, 1) + n["drop_high"] * max(x - 1, 0)
    k = 10 ** n["log_k500"] * math.exp(-fall)
    return altitude_km / (k * SUN_SETTING * (area_to_mass / 0.01) ** n["size"]
                          * (sun_number / 105.0) ** n["sun_strength"])


def predict_v5_years(altitude_km, area_to_mass, sun_number=None):
    if area_to_mass <= 0 or altitude_km > 2000:     # only low Earth orbit is covered
        return MAX_YEARS
    if sun_number is None:
        sun_number = past_year_sun()
    above = 0.0                                     # time to sink down to 600 km
    if altitude_km > 600:
        above = (_years(altitude_km, area_to_mass, sun_number, V5)
                 - _years(600, area_to_mass, sun_number, V5))
    below = _years(min(altitude_km, 600), area_to_mass, sun_number, V4)
    return round(min(MAX_YEARS, max(0.1, above + below)), 2)
