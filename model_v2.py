# Decay model v2: the old model plus two Sun changes
import pandas as pd
import calculations

STRENGTH = 1.5      # how strongly the Sun affects the answer
MIDDLE_SUN = 105.0  # starting point for the Sun number


def predict_v2(altitude, mass, area, sun_number):
    calculations.get_solar_flux = lambda: MIDDLE_SUN
    years = calculations.predict_decay_years(altitude, area / mass)
    # Change 1: use this satellite's own Sun number
    # Change 2: let it matter more
    return years / (sun_number / MIDDLE_SUN) ** STRENGTH


if __name__ == "__main__":
    # Check: run v2 on the PRACTICE satellites only
    practice = pd.read_csv("practice_sun.csv", dtype=str)
    details = pd.read_csv("candidates_139.csv", dtype=str)
    sats = practice.merge(details[["Satcat", "DryMass", "Length", "Diameter"]], on="Satcat")

    errors = []
    for _, s in sats.iterrows():
        predicted = predict_v2(float(s["mean_altitude_km"]), float(s["DryMass"]),
                               float(s["Length"]) * float(s["Diameter"]),
                               float(s["avg_f107"]))
        errors.append(abs(predicted - 5.0) / 5.0 * 100)

    print("Satellites:", len(errors))
    print("v2 practice error:", round(sum(errors) / len(errors), 1), "%")
