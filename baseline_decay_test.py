"""
baseline_decay_test.py

Runs the CURRENT (v1) decay model on a table of satellites with known reentry
dates and reports how far off each prediction is. Satellites marked "tuned"
are the four the v1 coefficients were fitted to; satellites marked "unseen"
are the independent test.

Usage:
    python baseline_decay_test.py --repo <folder with calculations.py> --csv test_satellites.csv
    python baseline_decay_test.py --repo <folder> --csv test_satellites.csv --lock

--lock saves a fingerprint (hash) of the "unseen" rows next to the CSV. Commit
that .lock file to Git. Later runs warn loudly if the unseen rows were edited
after locking. This makes edits visible; it cannot stop them.

The model is NOT modified. For each satellite, the solar-flux lookup is
replaced with that satellite's own mean F10.7, because the model normally
fetches today's flux, which is wrong for a historical decay.
"""
import argparse
import csv
import hashlib
import importlib.util
import statistics
from datetime import date
from pathlib import Path

CALIBRATION_F107 = 150.0  # the flux the v1 coefficients were calibrated at
LOCK_FIELDS = ["name", "norad_id", "start_date", "reentry_date",
               "start_altitude_km", "inclination_deg", "mass_kg",
               "area_m2", "mean_f107", "actual_years"]


def load_model(repo):
    path = Path(repo) / "calculations.py"
    spec = importlib.util.spec_from_file_location("calculations", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def num(text):
    text = (text or "").strip()
    return float(text) if text else None


def actual_years(row):
    given = num(row.get("actual_years"))
    if given is not None:
        return given
    start = (row.get("start_date") or "").strip()
    end = (row.get("reentry_date") or "").strip()
    if start and end:
        return (date.fromisoformat(end) - date.fromisoformat(start)).days / 365.25
    return None


def lock_fingerprint(rows):
    unseen = [r for r in rows if r["set"].strip() == "unseen"]
    lines = sorted("|".join((r.get(f) or "").strip() for f in LOCK_FIELDS)
                   for r in unseen)
    return hashlib.sha256("\n".join(lines).encode()).hexdigest(), len(unseen)


def summarize(label, results):
    if not results:
        return
    abs_err = [abs(r["error_pct"]) for r in results]
    signed = [r["error_pct"] for r in results]
    print(f"  {label:<14} n={len(results):<3} mean abs error {statistics.mean(abs_err):6.1f}%"
          f"   median {statistics.median(abs_err):6.1f}%"
          f"   bias {statistics.mean(signed):+6.1f}%")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True)
    ap.add_argument("--csv", required=True)
    ap.add_argument("--out", default="baseline_results.csv")
    ap.add_argument("--lock", action="store_true")
    args = ap.parse_args()

    with open(args.csv, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    lock_path = Path(args.csv).with_suffix(".lock")
    digest, n_unseen = lock_fingerprint(rows)
    if args.lock:
        lock_path.write_text(digest + "\n")
        print(f"Locked {n_unseen} unseen satellites -> {lock_path}")
    elif lock_path.exists():
        if lock_path.read_text().strip() == digest:
            print(f"Unseen set matches the lock ({n_unseen} satellites).")
        else:
            print("!! WARNING: the unseen rows changed since the lock was made. !!")
            print("!! Results below are NOT a clean independent test.           !!")

    model = load_model(args.repo)
    results, skipped = [], []

    for row in rows:
        name, group = row["name"].strip(), row["set"].strip()
        alt, mass = num(row.get("start_altitude_km")), num(row.get("mass_kg"))
        area, truth = num(row.get("area_m2")), actual_years(row)
        flux = num(row.get("mean_f107"))
        incl = num(row.get("inclination_deg")) or 0.0

        if flux is None and group == "tuned":
            flux = CALIBRATION_F107

        missing = [k for k, v in (("start_altitude_km", alt), ("mass_kg", mass),
                                  ("area_m2", area), ("actual_years or dates", truth),
                                  ("mean_f107", flux)) if v is None]
        if missing:
            skipped.append((name, missing))
            continue

        model.get_solar_flux = lambda f=flux: f   # per-satellite historical flux
        predicted = model.RiskCalculator(mass, area, alt, incl, 1).predict_decay_years()
        error = (predicted - truth) / truth * 100
        results.append({"name": name, "set": group, "band": row.get("band", ""),
                        "altitude_km": alt, "mean_f107": flux,
                        "predicted_years": round(predicted, 2),
                        "actual_years": round(truth, 2),
                        "error_pct": round(error, 1)})

    print(f"\n{'Satellite':<26}{'Set':<8}{'Alt km':>7}{'F10.7':>7}{'Predicted':>11}{'Actual':>9}{'Error':>9}")
    for r in results:
        print(f"{r['name'][:25]:<26}{r['set']:<8}{r['altitude_km']:>7.0f}{r['mean_f107']:>7.0f}"
              f"{r['predicted_years']:>11.1f}{r['actual_years']:>9.1f}{r['error_pct']:>+8.1f}%")

    print("\nSummary (error = (predicted - actual) / actual; bias > 0 means predicts too long)")
    for group in ("tuned", "unseen"):
        summarize(group, [r for r in results if r["set"] == group])
    for band in sorted({r["band"] for r in results if r["set"] == "unseen" and r["band"]}):
        summarize("unseen " + band, [r for r in results if r["set"] == "unseen" and r["band"] == band])

    if skipped:
        print("\nSkipped (missing data):")
        for name, missing in skipped:
            print(f"  {name}: needs {', '.join(missing)}")

    if results:
        with open(args.out, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(results[0].keys()))
            writer.writeheader()
            writer.writerows(results)
        print(f"\nWrote {args.out}")


if __name__ == "__main__":
    main()
