"""
conjunction.py — Sprint 2: Live Conjunction Detection
 
Fetches real TLE data from Celestrak, propagates orbits using sgp4,
and finds closest approach events (conjunctions) for a target satellite.
 
Uses sgp4 >= 2.7 which correctly handles NORAD catalog IDs > 99,999
(the catalog exceeded 99,999 objects in 2024 — legacy parsers break on these).
 
Approach:
  1. Fetch TLE for the target satellite from Celestrak by NORAD ID
  2. Fetch a tracked-object catalog (a named group, e.g. LEO debris)
  3. Rough pass: check every COARSE_STEP_SEC seconds and use the relative
     velocity to flag any object that could come within the threshold
  4. Close-up: re-check each flagged moment every second to find the real
     closest distance and time
  5. Keep the single closest-approach event per catalog object
  6. Return events sorted by miss distance (closest first)
 
"""
 
import os
import time
import numpy as np
import requests
from sgp4.api import Satrec, SatrecArray, jday
from datetime import datetime, timezone, timedelta
 
# ── Constants ─────────────────────────────────────────────────────────────────
 
COARSE_STEP_SEC = 60        # rough-pass spacing
SCREEN_MARGIN_KM = 15.0     # covers orbit curvature within half a rough step
MAX_CATALOG_OBJECTS = 600   # cap to keep response fast on e2-medium
 
# Celestrak TLE group URLs.
# "visual"  ~200 bright/large objects — good fast demo
# "stations"   ISS, CSS, etc.
# "active"  ~6000 active payloads (slower, more realistic)
# "cosmos-1408-debris"  ~1500 Russian ASAT debris fragments at ~450–600 km
# "fengyun-1c-debris"   ~3000 Chinese ASAT debris at ~800 km
CATALOG_GROUPS = {
    "visual":            "https://celestrak.org/NORAD/elements/gp.php?GROUP=visual&FORMAT=tle",
    "stations":          "https://celestrak.org/NORAD/elements/gp.php?GROUP=stations&FORMAT=tle",
    "active":            "https://celestrak.org/NORAD/elements/gp.php?GROUP=active&FORMAT=tle",
    "cosmos-debris":     "https://celestrak.org/NORAD/elements/gp.php?GROUP=cosmos-1408-debris&FORMAT=tle",
    "fengyun-debris":    "https://celestrak.org/NORAD/elements/gp.php?GROUP=fengyun-1c-debris&FORMAT=tle",
    "iridium-debris":    "https://celestrak.org/NORAD/elements/gp.php?GROUP=iridium-33-debris&FORMAT=tle",
}
 
DEFAULT_GROUP = "visual"    # fast default for the API
 
# Individual satellite lookup (returns 3-line TLE for one NORAD ID)
CELESTRAK_QUERY_URL = "https://celestrak.org/NORAD/elements/gp.php?CATNR={norad_id}&FORMAT=tle"
 
 
# ── TLE Fetching ───────────────────────────────────────────────────────────────
 
def fetch_tle_text(url: str, timeout: int = 10) -> str:
    """Download raw TLE text from a URL. Raises on HTTP error."""
    resp = requests.get(url, timeout=timeout)
    resp.raise_for_status()
    return resp.text
 
 
def parse_tle_block(tle_text: str) -> list[dict]:
    """
    Parse a block of 3-line TLE text into a list of dicts.
    Handles both 3-line (name + line1 + line2) and 2-line formats.
    Returns: [{"name": str, "line1": str, "line2": str}, ...]
    """
    lines = [l.strip() for l in tle_text.strip().splitlines() if l.strip()]
    entries = []
    i = 0
    while i < len(lines):
        # Detect 3-line block: line[i] is the name (doesn't start with 1 or 2)
        if not lines[i].startswith("1 ") and not lines[i].startswith("2 "):
            if i + 2 < len(lines) and lines[i+1].startswith("1 ") and lines[i+2].startswith("2 "):
                entries.append({
                    "name":  lines[i],
                    "line1": lines[i+1],
                    "line2": lines[i+2],
                })
                i += 3
                continue
        # 2-line block fallback
        if lines[i].startswith("1 ") and i + 1 < len(lines) and lines[i+1].startswith("2 "):
            norad_id = lines[i][2:7].strip()
            entries.append({
                "name":  f"OBJECT {norad_id}",
                "line1": lines[i],
                "line2": lines[i+1],
            })
            i += 2
            continue
        i += 1
    return entries
 
 
# ── Saved-snapshot fallback ───────────────────────────────────────────────────
# If Celestrak cannot be reached (some cloud hosts are blocked), the scan falls
# back to TLE files saved next to this file, named tle_<group>.tle
# (for example tle_visual.tle, tle_active.tle). Live data is always tried first.
 
SNAPSHOT_DIR = os.path.dirname(os.path.abspath(__file__))
LIVE_TIMEOUT_SEC = 15
LIVE_RETRY_AFTER_SEC = 600      # after a live failure, skip live attempts for 10 min
 
_live_down_until = 0.0
_sources_used = set()           # filled with "live" and/or "snapshot" during a scan
 
 
def snapshot_path(group: str) -> str:
    return os.path.join(SNAPSHOT_DIR, f"tle_{group}.tle")
 
 
def get_group_entries(group: str) -> list[dict]:
    """
    Return parsed TLE entries for a catalog group.
    Tries live Celestrak first; on any failure, uses the saved snapshot file.
    Returns [] if neither is available.
    """
    global _live_down_until
 
    if group in CATALOG_GROUPS and time.time() >= _live_down_until:
        try:
            text = fetch_tle_text(CATALOG_GROUPS[group], timeout=LIVE_TIMEOUT_SEC)
            entries = parse_tle_block(text)
            if not entries:
                raise ValueError("response contained no TLE data")
            _sources_used.add("live")
            return entries
        except Exception as e:
            print(f"[Celestrak] Live fetch of '{group}' failed: {e}")
            _live_down_until = time.time() + LIVE_RETRY_AFTER_SEC
 
    path = snapshot_path(group)
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8", errors="ignore") as f:
                entries = parse_tle_block(f.read())
            if entries:
                print(f"[Snapshot] Loaded {len(entries)} objects from {os.path.basename(path)}")
                _sources_used.add("snapshot")
                return entries
        except Exception as e:
            print(f"[Snapshot] Could not read {path}: {e}")
    return []
 
 
def tle_epoch_date(line1: str) -> str:
    """Return the TLE epoch date (YYYY-MM-DD) from line 1, or 'unknown'."""
    try:
        yy = int(line1[18:20])
        doy = float(line1[20:32])
        year = 2000 + yy if yy < 57 else 1900 + yy
        return (datetime(year, 1, 1) + timedelta(days=doy - 1)).strftime("%Y-%m-%d")
    except Exception:
        return "unknown"
 
 
def fetch_target_tle(norad_id: int) -> dict | None:
    """
    Find TLE for a single satellite by searching catalog groups
    (live Celestrak first, saved snapshot as fallback).
    """
    norad_str = str(norad_id).zfill(5)
 
    for group in ["stations", "visual", "active"]:
        entries = get_group_entries(group)
        for entry in entries:
            if entry["line1"][2:7].strip() == norad_str:
                print(f"[TLE] Found NORAD {norad_id} ({entry['name'].strip()}) in group '{group}'")
                return entry
        print(f"[TLE] NORAD {norad_id} not in '{group}', trying next...")
 
    print(f"[TLE] NORAD {norad_id} not found in any searched catalog group.")
    return None
 
 
def fetch_catalog(group: str = DEFAULT_GROUP) -> list[dict]:
    """Fetch a TLE catalog group (live Celestrak first, saved snapshot as fallback)."""
    if group not in CATALOG_GROUPS:
        group = DEFAULT_GROUP
    entries = get_group_entries(group)
    print(f"[TLE] Loaded {len(entries)} objects from group '{group}'")
    return entries[:MAX_CATALOG_OBJECTS]
 
 
# ── Orbital Propagation ────────────────────────────────────────────────────────
 
def build_satrec(tle: dict) -> Satrec | None:
    """Build an sgp4 Satrec from a TLE dict. Returns None if TLE is invalid."""
    try:
        sat = Satrec.twoline2rv(tle["line1"], tle["line2"])
        return sat
    except Exception:
        return None
 
 
def eci_position(satrec: Satrec, dt: datetime) -> np.ndarray | None:
    """
    Propagate satrec to datetime dt and return ECI position in km as (3,) array.
    Returns None if propagation error (decayed, not yet launched, etc.).
    """
    jd, fr = jday(dt.year, dt.month, dt.day,
                  dt.hour, dt.minute, dt.second + dt.microsecond / 1e6)
    e, r, v = satrec.sgp4(jd, fr)
    if e != 0:   # sgp4 error code; 0 = success
        return None
    return np.array(r)   # km in ECI frame
 
 
def altitude_from_eci(pos_km: np.ndarray) -> float:
    """Compute altitude above Earth's surface from ECI position vector."""
    R_EARTH_KM = 6378.137
    return float(np.linalg.norm(pos_km) - R_EARTH_KM)
 
 
# ── Close-approach search ──────────────────────────────────────────────────────

def _closest_on_line(dr, dv, limit_sec):
    """
    Closest distance if the two objects moved in straight lines for up to
    limit_sec either side of a sample. Returns (distance_km, offset_sec).
    """
    speed_sq = np.sum(dv * dv, axis=-1)
    with np.errstate(invalid="ignore", divide="ignore"):
        tau = np.where(speed_sq > 0, -np.sum(dr * dv, axis=-1) / speed_sq, 0.0)
    tau = np.clip(tau, -limit_sec, limit_sec)
    return np.linalg.norm(dr + dv * tau[..., None], axis=-1), tau


def closest_approaches(target: Satrec, others: list[Satrec], start: datetime,
                       hours: float, threshold_km: float) -> dict:
    """
    Closest approach under threshold_km for each object in `others`.
    Returns {index: (miss_km, seconds_after_start, target_r, other_r, rel_speed_km_s)}.
    """
    if not others:
        return {}
    jd0, fr0 = jday(start.year, start.month, start.day, start.hour,
                    start.minute, start.second + start.microsecond / 1e6)
    end_sec = hours * 3600.0

    def propagate(sat, secs):
        e, r, v = sat.sgp4_array(np.full(len(secs), jd0), fr0 + secs / 86400.0)
        r[e != 0] = np.nan
        return r, v

    # 1. Rough pass, in chunks so memory stays small
    coarse = np.append(np.arange(0.0, end_sec, COARSE_STEP_SEC), end_sec)
    array = SatrecArray(others)
    flagged = {}
    for c in range(0, len(coarse), 120):
        secs = coarse[c:c + 120]
        t_r, t_v = propagate(target, secs)
        e, r, v = array.sgp4(np.full(len(secs), jd0), fr0 + secs / 86400.0)
        r[e != 0] = np.nan
        dist, _ = _closest_on_line(r - t_r, v - t_v, COARSE_STEP_SEC / 2)
        for i, k in zip(*np.nonzero(dist < threshold_km + SCREEN_MARGIN_KM)):
            flagged.setdefault(int(i), []).append(float(secs[k]))

    # 2. Close-up: one-second samples around every flagged moment
    offsets = np.arange(-COARSE_STEP_SEC / 2, COARSE_STEP_SEC / 2 + 1)
    best = {}
    for i, moments in flagged.items():
        for moment in moments:
            secs = np.clip(moment + offsets, 0.0, end_sec)
            t_r, t_v = propagate(target, secs)
            r, v = propagate(others[i], secs)
            dist, tau = _closest_on_line(r - t_r, v - t_v, 0.5)
            # never step outside the requested window
            tau = np.clip(secs + tau, 0.0, end_sec) - secs
            dist = np.linalg.norm((r - t_r) + (v - t_v) * tau[:, None], axis=1)
            if np.all(np.isnan(dist)):
                continue
            k = int(np.nanargmin(dist))
            if dist[k] < threshold_km and (i not in best or dist[k] < best[i][0]):
                best[i] = (float(dist[k]), float(secs[k] + tau[k]),
                           t_r[k] + t_v[k] * tau[k], r[k] + v[k] * tau[k],
                           float(np.linalg.norm(v[k] - t_v[k])))
    return best


# ── Conjunction Detection ──────────────────────────────────────────────────────

def find_conjunctions(
    norad_id: int,
    hours: float = 24.0,
    threshold_km: float = 10.0,
    catalog_group: str = DEFAULT_GROUP,
) -> dict:
    """
    Main function: detect conjunctions for a target satellite.
 
    Args:
        norad_id:      NORAD catalog ID of the satellite to protect
        hours:         how many hours ahead to scan (max 72)
        threshold_km:  flag events closer than this (km)
        catalog_group: which Celestrak group to scan against
 
    Returns dict with:
        target: name, norad_id, altitude_km
        conjunctions: list sorted by miss_distance_km (closest first)
        scan_metadata: object counts, timing, data source
    """
    _sources_used.clear()
    hours = min(float(hours), 72.0)      # cap at 72 hours
    threshold_km = float(threshold_km)
 
    # ── 1. Fetch target TLE ──────────────────────────────────────────────────
    target_tle = fetch_target_tle(norad_id)
    if target_tle is None:
        return {
            "error": f"Could not fetch TLE for NORAD ID {norad_id}. "
                     "Check the ID is valid and Celestrak is reachable. "
                     "(No saved snapshot file was found either.)",
            "target": {"norad_id": norad_id},
            "conjunctions": [],
        }
 
    target_satrec = build_satrec(target_tle)
    if target_satrec is None:
        return {
            "error": f"Could not parse TLE for NORAD ID {norad_id}.",
            "target": {"norad_id": norad_id},
            "conjunctions": [],
        }
 
    # Get target's current altitude
    now = datetime.now(timezone.utc)
    target_pos_now = eci_position(target_satrec, now)
    target_altitude = altitude_from_eci(target_pos_now) if target_pos_now is not None else None
 
    # ── 2. Fetch catalog ─────────────────────────────────────────────────────
    catalog_entries = fetch_catalog(catalog_group)
    if not catalog_entries:
        return {
            "error": f"Could not fetch catalog group '{catalog_group}'. "
                     f"Live feed unreachable and no saved snapshot (tle_{catalog_group}.tle) found.",
            "target": {"name": target_tle["name"], "norad_id": norad_id},
            "conjunctions": [],
        }
 
    # Remove the target itself from the catalog (avoid self-conjunction)
    catalog_entries = [
        e for e in catalog_entries
        if e["line1"][2:7].strip() != str(norad_id).zfill(5)
    ]
 
    # Build Satrec objects (skip invalid TLEs)
    catalog_satrecs = []
    catalog_names   = []
    catalog_norad_ids = []
    for entry in catalog_entries:
        sat = build_satrec(entry)
        if sat is not None:
            catalog_satrecs.append(sat)
            catalog_names.append(entry["name"])
            # Extract NORAD ID from line 1 (chars 2-6)
            catalog_norad_ids.append(entry["line1"][2:7].strip())
 
    n_objects = len(catalog_satrecs)
    print(f"[Conjunction] Scanning {n_objects} objects over {hours:.0f} hours "
          f"(threshold {threshold_km} km)")
 
    # ── 3. Find closest approaches ───────────────────────────────────────────
    best_approach = closest_approaches(target_satrec, catalog_satrecs,
                                       now, hours, threshold_km)

    # ── 4. Build results ─────────────────────────────────────────────────────
    conjunctions = []
    for idx, (miss_dist, tca_sec, _, c_pos, speed_km_s) in best_approach.items():
        tca_time = now + timedelta(seconds=tca_sec)
        cat_alt = altitude_from_eci(c_pos)
        rel_speed_note = f"~{speed_km_s * 1000:.0f} m/s"

        # Time to closest approach from now
        minutes_until_tca = (tca_time - now).total_seconds() / 60
 
        # Severity label
        if miss_dist < 1.0:
            severity = "CRITICAL"
        elif miss_dist < 3.0:
            severity = "HIGH"
        elif miss_dist < 7.0:
            severity = "MODERATE"
        else:
            severity = "LOW"
 
        conjunctions.append({
            "object_name":         catalog_names[idx].strip(),
            "object_norad_id":     catalog_norad_ids[idx],
            "miss_distance_km":    round(miss_dist, 3),
            "time_of_closest_approach_utc": tca_time.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "minutes_until_tca":   round(minutes_until_tca, 1),
            "object_altitude_km":  round(cat_alt, 1) if cat_alt is not None else None,
            "relative_speed":      rel_speed_note,
            "severity":            severity,
        })
 
    # Sort by miss distance (closest first)
    conjunctions.sort(key=lambda x: x["miss_distance_km"])
 
    if "snapshot" in _sources_used and "live" not in _sources_used:
        data_source = (f"Saved Celestrak snapshot (TLE epoch {tle_epoch_date(target_tle['line1'])}) "
                       "- live feed unreachable")
    elif "snapshot" in _sources_used:
        data_source = "Celestrak (live data, partly from saved snapshot)"
    else:
        data_source = "Celestrak (live TLE)"
 
    return {
        "target": {
            "name":        target_tle["name"].strip(),
            "norad_id":    norad_id,
            "altitude_km": round(target_altitude, 1) if target_altitude else None,
        },
        "conjunctions":   conjunctions,
        "scan_metadata": {
            "catalog_group":      catalog_group,
            "objects_scanned":    n_objects,
            "time_window_hours":  hours,
            "threshold_km":       threshold_km,
            "coarse_step_sec":    COARSE_STEP_SEC,
            "scan_start_utc":     now.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "scan_end_utc":       (now + timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "data_source":        data_source,
            "sgp4_version":       ">=2.7 (5-digit NORAD ID compatible)",
        },
    }
 
 
# ── Self-test ──────────────────────────────────────────────────────────────────
 
if __name__ == "__main__":
    import json, time
 
    print("\n" + "="*60)
    print("CONJUNCTION DETECTION — Self Test")
    print("="*60)
    print("Target: ISS (NORAD 25544)")
    print("Catalog: visual (bright/large LEO objects ~200 objects)")
    print("Window: 24 hours, threshold: 10 km")
    print("-"*60)
 
    t0 = time.time()
    result = find_conjunctions(
        norad_id=25544,
        hours=24,
        threshold_km=10,
        catalog_group="visual",
    )
    elapsed = time.time() - t0
 
    print(f"\nScan completed in {elapsed:.1f}s")
    if "error" in result:
        print(f"ERROR: {result['error']}")
    else:
        print(f"Target: {result['target']['name']} at {result['target']['altitude_km']} km")
    print(f"Objects scanned: {result['scan_metadata']['objects_scanned']}")
    print(f"Conjunctions found: {len(result['conjunctions'])}")
 
    if result["conjunctions"]:
        print("\nTop 5 closest approaches:")
        for c in result["conjunctions"][:5]:
            print(f"  [{c['severity']:8}] {c['object_name'][:30]:30} "
                  f"  {c['miss_distance_km']:6.2f} km  "
                  f"  TCA in {c['minutes_until_tca']:.0f} min")
    else:
        print("\nNo conjunctions found below threshold in this catalog.")
        print("Try increasing threshold_km or using catalog_group='active'.")
 
    print("\nFull JSON output:")
    print(json.dumps(result, indent=2))
