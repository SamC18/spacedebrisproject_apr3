"""
maneuver.py — Sprint 3: Collision Avoidance Maneuver Optimizer

Given a conjunction event (target satellite + debris object + time of closest
approach), this module computes the minimum-fuel impulsive burn needed to
increase the miss distance above a safe threshold.

Physics approach:
  - Circular starting orbit, one instant burn made now
  - Movement by the time of closest approach from the Clohessy-Wiltshire equations
  - Burns in four directions: prograde, retrograde, radial, normal

All math uses numpy only. No GPU required.
"""

import numpy as np
from datetime import datetime, timezone, timedelta

# ── Physical constants ─────────────────────────────────────────────────────────
GM        = 398600.4418   # Earth gravitational parameter, km^3/s^2
R_EARTH   = 6378.137      # Earth equatorial radius, km
SAFE_MISS_DISTANCE_KM = 5.0   # Industry standard minimum miss distance

# ── Orbital mechanics helpers ─────────────────────────────────────────────────

def orbital_velocity(altitude_km: float) -> float:
    """
    Circular orbit speed at given altitude using vis-viva.
    v = sqrt(GM / r)  where r = R_earth + altitude
    Returns speed in km/s.
    """
    r = R_EARTH + altitude_km
    return np.sqrt(GM / r)


def orbital_period(altitude_km: float) -> float:
    """Orbital period in seconds for circular orbit at altitude."""
    r = R_EARTH + altitude_km
    return 2 * np.pi * np.sqrt(r**3 / GM)


def delta_v_hohmann_raise(altitude_km: float, delta_alt_km: float) -> float:
    """
    Delta-V for the first burn of a Hohmann transfer to raise orbit by delta_alt_km.
    Used to estimate the prograde burn needed to shift the orbit enough to
    avoid a conjunction.

    v_transfer = sqrt(GM * (2/r1 - 1/a_transfer))
    dv = v_transfer - v_circular
    """
    r1 = R_EARTH + altitude_km
    r2 = R_EARTH + altitude_km + delta_alt_km
    a_transfer = (r1 + r2) / 2.0

    v_circular   = np.sqrt(GM / r1)
    v_transfer   = np.sqrt(GM * (2.0 / r1 - 1.0 / a_transfer))
    return abs(v_transfer - v_circular)   # km/s


def movement_from_dv(
    dv_km_s: float,
    minutes_to_tca: float,
    altitude_km: float,
    burn_direction: str,
) -> float:
    """
    How far (km) a burn made now puts the satellite from where it would
    otherwise have been at the time of closest approach.

    Clohessy-Wiltshire equations for an instant burn from a circular orbit.
    n = mean motion (rad/s), t = seconds until closest approach.
    """
    t = minutes_to_tca * 60.0
    n = 2 * np.pi / orbital_period(altitude_km)
    s, c = np.sin(n * t), np.cos(n * t)

    if burn_direction in ("prograde", "retrograde"):
        up    = 2.0 * dv_km_s / n * (1.0 - c)
        along = 4.0 * dv_km_s / n * s - 3.0 * dv_km_s * t
        return float(np.hypot(up, along))
    if burn_direction == "radial":
        up    = dv_km_s / n * s
        along = -2.0 * dv_km_s / n * (1.0 - c)
        return float(np.hypot(up, along))
    if burn_direction == "normal":
        return float(abs(dv_km_s / n * s))
    return 0.0


def find_minimum_dv_burn(
    altitude_km: float,
    minutes_to_tca: float,
    current_miss_km: float,
    target_miss_km: float = SAFE_MISS_DISTANCE_KM,
) -> list:
    """
    Smallest burn in each direction that moves the satellite far enough.

    Only the size of the current miss is known, not which side the other object
    is on, so the satellite must move target + current miss. The reported
    new miss is the movement minus the current miss (an estimate).
    """
    needed_km = target_miss_km + current_miss_km
    max_dv = 0.5   # km/s
    results = []

    for direction in ["prograde", "retrograde", "radial", "normal"]:
        # movement grows in direct proportion to the size of the burn
        per_unit = movement_from_dv(1.0, minutes_to_tca, altitude_km, direction)
        achievable = per_unit * max_dv >= needed_km
        dv = needed_km / per_unit if achievable else max_dv
        results.append({
            "direction":   direction,
            "dv_km_s":     round(dv, 7),
            "dv_m_s":      round(dv * 1000, 3),
            "achievable":  bool(achievable),
            "new_miss_km": round(max(0.0, per_unit * dv - current_miss_km), 2),
        })

    # Burns that work come first (cheapest first), then the closest to working
    results.sort(key=lambda x: (not x["achievable"], x["dv_m_s"], -x["new_miss_km"]))
    return results


def fuel_mass_required(dv_m_s: float, spacecraft_mass_kg: float,
                        isp_s: float = 220.0) -> float:
    """
    Tsiolkovsky rocket equation: mass of propellant needed for a delta-V burn.
    dv = Isp * g0 * ln(m0 / m1)
    → m_fuel = m0 * (1 - exp(-dv / (Isp * g0)))

    Default Isp = 220s (typical monopropellant hydrazine thruster).
    Returns fuel mass in kg.
    """
    g0 = 9.80665   # m/s^2
    dv = dv_m_s    # m/s
    exhaust_velocity = isp_s * g0   # m/s
    fuel_fraction = 1.0 - np.exp(-dv / exhaust_velocity)
    return round(spacecraft_mass_kg * fuel_fraction, 4)


def burn_timing_recommendation(minutes_to_tca: float) -> dict:
    """The burn sizes assume an immediate burn, so the advice must say so."""
    note = ("These numbers assume the burn happens now. Waiting changes how much "
            "is needed, so compute again with the new time.")
    return {"timing": "IMMEDIATE", "note": note, "minutes_to_tca": round(minutes_to_tca, 1)}


# ── Main optimizer function ────────────────────────────────────────────────────

def optimize_avoidance_maneuver(
    altitude_km:       float,
    inclination_deg:   float,
    spacecraft_mass_kg: float,
    miss_distance_km:  float,
    minutes_to_tca:    float,
    object_name:       str = "Unknown debris object",
    target_miss_km:    float = SAFE_MISS_DISTANCE_KM,
    isp_s:             float = 220.0,
) -> dict:
    """
    Main entry point: compute the optimal avoidance maneuver for a conjunction.

    Args:
        altitude_km:        Current orbital altitude (km)
        inclination_deg:    Orbital inclination (degrees)
        spacecraft_mass_kg: Dry mass of spacecraft (kg)
        miss_distance_km:   Current predicted miss distance (km)
        minutes_to_tca:     Minutes until time of closest approach
        object_name:        Name of the threatening object
        target_miss_km:     Desired minimum miss distance after maneuver (km)
        isp_s:              Specific impulse of thrusters (seconds)

    Returns:
        Full maneuver report dict with recommended burn and all options.
    """
    # ── Validate inputs ───────────────────────────────────────────────────────
    if miss_distance_km >= target_miss_km:
        return {
            "status": "NO_MANEUVER_NEEDED",
            "message": f"Current miss distance {miss_distance_km:.2f} km already exceeds safe threshold {target_miss_km} km.",
            "current_miss_km": miss_distance_km,
            "target_miss_km":  target_miss_km,
        }

    if minutes_to_tca <= 0:
        return {
            "status": "TCA_PASSED",
            "message": "Time of closest approach has already passed.",
        }

    # ── Orbital context ───────────────────────────────────────────────────────
    v_orbital   = orbital_velocity(altitude_km)       # km/s
    period_min  = orbital_period(altitude_km) / 60.0  # minutes
    r           = R_EARTH + altitude_km               # km

    # ── Find burn options ─────────────────────────────────────────────────────
    burn_options = find_minimum_dv_burn(
        altitude_km=altitude_km,
        minutes_to_tca=minutes_to_tca,
        current_miss_km=miss_distance_km,
        target_miss_km=target_miss_km,
    )

    # Best option = minimum dv that is achievable
    achievable = [b for b in burn_options if b["achievable"]]
    if not achievable:
        best = burn_options[0]   # show least-bad option even if not achievable
    else:
        best = achievable[0]

    # ── Fuel calculation for best burn ────────────────────────────────────────
    fuel_kg = fuel_mass_required(best["dv_m_s"], spacecraft_mass_kg, isp_s)

    # ── Burn timing ───────────────────────────────────────────────────────────
    timing = burn_timing_recommendation(minutes_to_tca)

    # ── Kessler risk context ──────────────────────────────────────────────────
    # Rough probability increase if NO maneuver is executed
    # Based on Poisson model: P(collision) ≈ 1 - exp(-flux * area * dt)
    # We use miss distance as proxy for collision probability scaling
    if miss_distance_km < 1.0:
        risk_without_maneuver = "CRITICAL — collision probability >1%"
    elif miss_distance_km < 3.0:
        risk_without_maneuver = "HIGH — collision probability ~0.1%"
    elif miss_distance_km < 5.0:
        risk_without_maneuver = "MODERATE — collision probability ~0.01%"
    else:
        risk_without_maneuver = "LOW — below standard threshold"

    # ── New altitude after prograde burn ──────────────────────────────────────
    # Hohmann raise: delta_alt = 2 * a * dv / v (approximate)
    if best["direction"] in ["prograde", "retrograde"]:
        sign = 1 if best["direction"] == "prograde" else -1
        delta_alt = sign * 2 * (R_EARTH + altitude_km) * best["dv_km_s"] / v_orbital
        new_altitude = round(altitude_km + delta_alt, 1)
    else:
        new_altitude = altitude_km   # normal/radial burns don't change altitude significantly

    # ── Build full report ─────────────────────────────────────────────────────
    return {
        "status": "MANEUVER_COMPUTED",

        "conjunction_summary": {
            "threatening_object":  object_name,
            "current_miss_km":     round(miss_distance_km, 3),
            "minutes_to_tca":      round(minutes_to_tca, 1),
            "risk_if_no_maneuver": risk_without_maneuver,
        },

        "recommended_burn": {
            "direction":       best["direction"],
            "delta_v_m_s":     best["dv_m_s"],
            "delta_v_km_s":    best["dv_km_s"],
            "new_miss_km":     best["new_miss_km"],
            "fuel_required_kg": fuel_kg,
            "new_altitude_km": new_altitude,
            "achievable":      best["achievable"],
        },

        "burn_timing": timing,

        "orbital_context": {
            "current_altitude_km":   round(altitude_km, 1),
            "inclination_deg":       round(inclination_deg, 2),
            "orbital_velocity_km_s": round(v_orbital, 4),
            "orbital_period_min":    round(period_min, 2),
            "spacecraft_mass_kg":    spacecraft_mass_kg,
            "isp_s":                 isp_s,
        },

        "all_burn_options": burn_options,

        "safe_threshold_km": target_miss_km,

        "science_note": (
            "Estimate only. Movement uses the Clohessy-Wiltshire equations for a "
            "circular orbit. The other object's direction is not known here, so the "
            "new miss distance is not guaranteed. Fuel uses the Tsiolkovsky rocket "
            f"equation with Isp={isp_s}s."
        ),
    }


# ── Self-test ──────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import json

    print("\n" + "="*60)
    print("MANEUVER OPTIMIZER — Self Test")
    print("="*60)

    # Test Case 1: ISS-like parameters, moderate conjunction
    print("\n--- Test 1: ISS-like orbit, 4.2 km miss distance, TCA in 90 min ---")
    result1 = optimize_avoidance_maneuver(
        altitude_km=408,
        inclination_deg=51.6,
        spacecraft_mass_kg=420000,
        miss_distance_km=4.2,
        minutes_to_tca=90,
        object_name="COSMOS 2251 DEBRIS",
        target_miss_km=5.0,
        isp_s=220,
    )
    print(f"Status: {result1['status']}")
    if result1["status"] == "MANEUVER_COMPUTED":
        rb = result1["recommended_burn"]
        print(f"Recommended burn:  {rb['direction'].upper()}")
        print(f"Delta-V required:  {rb['delta_v_m_s']:.3f} m/s")
        print(f"Fuel required:     {rb['fuel_required_kg']:.4f} kg")
        print(f"New miss distance: {rb['new_miss_km']:.2f} km")
        print(f"Burn timing:       {result1['burn_timing']['timing']}")
        print(f"\nAll options:")
        for opt in result1["all_burn_options"]:
            status = "OK" if opt["achievable"] else "INSUFFICIENT"
            print(f"  {opt['direction']:12} {opt['dv_m_s']:8.3f} m/s  →  {opt['new_miss_km']:6.2f} km  [{status}]")

    # Test Case 2: Small satellite, critical conjunction
    print("\n--- Test 2: Small satellite 550 km, 0.8 km miss, TCA in 25 min ---")
    result2 = optimize_avoidance_maneuver(
        altitude_km=550,
        inclination_deg=53.0,
        spacecraft_mass_kg=260,
        miss_distance_km=0.8,
        minutes_to_tca=25,
        object_name="IRIDIUM 33 DEBRIS",
        target_miss_km=5.0,
        isp_s=220,
    )
    print(f"Status: {result2['status']}")
    if result2["status"] == "MANEUVER_COMPUTED":
        rb = result2["recommended_burn"]
        print(f"Recommended burn:  {rb['direction'].upper()}")
        print(f"Delta-V required:  {rb['delta_v_m_s']:.3f} m/s")
        print(f"Fuel required:     {rb['fuel_required_kg']:.4f} kg")
        print(f"Burn timing:       {result2['burn_timing']['timing']}")
        print(f"Note:              {result2['burn_timing']['note']}")

    # Test Case 3: No maneuver needed
    print("\n--- Test 3: Miss distance already safe ---")
    result3 = optimize_avoidance_maneuver(
        altitude_km=550,
        inclination_deg=53.0,
        spacecraft_mass_kg=260,
        miss_distance_km=12.5,
        minutes_to_tca=180,
        object_name="DEBRIS OBJECT",
        target_miss_km=5.0,
    )
    print(f"Status: {result3['status']}")
    print(f"Message: {result3['message']}")

    print("\n--- Full JSON (Test 1) ---")
    print(json.dumps(result1, indent=2))
