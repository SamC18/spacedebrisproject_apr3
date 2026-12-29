"""Checks the burn math against a step-by-step simulation of the orbit."""
import numpy as np
import maneuver as m

PUSH = {"prograde": (0, 1, 0), "retrograde": (0, -1, 0), "radial": (1, 0, 0), "normal": (0, 0, 1)}


def fly(state, seconds):
    """Simple orbit simulator (Earth as a single point), independent of the app's formulas."""
    def rate(s):
        r = s[:3]
        return np.r_[s[3:], -m.GM * r / np.linalg.norm(r) ** 3]
    steps = max(1, int(np.ceil(seconds)))
    h = seconds / steps
    for _ in range(steps):
        a = rate(state); b = rate(state + h / 2 * a)
        c = rate(state + h / 2 * b); d = rate(state + h * c)
        state = state + h / 6 * (a + 2 * b + 2 * c + d)
    return state


def simulated_movement(altitude, minutes, dv, direction):
    r = m.R_EARTH + altitude
    start = np.array([r, 0, 0, 0, np.sqrt(m.GM / r), 0.0])
    burned = start.copy()
    burned[3:] += np.array(PUSH[direction]) * dv
    return np.linalg.norm(fly(burned, minutes * 60)[:3] - fly(start, minutes * 60)[:3])


def test_burns_move_as_far_as_promised():
    worst = 0.0
    for altitude in (400, 550, 800):
        for minutes in (10, 45, 90, 180):
            for o in m.find_minimum_dv_burn(altitude, minutes, 2.5, 5.0):
                if not o["achievable"] or o["dv_m_s"] > 20:
                    continue
                real = simulated_movement(altitude, minutes, o["dv_km_s"], o["direction"])
                error = abs(real - 7.5) / 7.5
                worst = max(worst, error)
                assert error < 0.02, (altitude, minutes, o["direction"], real)
    print(f"all checks passed, worst difference {worst * 100:.2f}%")


if __name__ == "__main__":
    test_burns_move_as_far_as_promised()
    r = m.optimize_avoidance_maneuver(550, 53, 500, 2.5, 90, target_miss_km=5.0)
    for o in r["all_burn_options"]:
        real = simulated_movement(550, 90, o["dv_km_s"], o["direction"])
        print(f"{o['direction']:11} {o['dv_m_s']:8.3f} m/s  simulated movement {real:.2f} km")
    print("recommended:", r["recommended_burn"]["direction"], r["recommended_burn"]["delta_v_m_s"], "m/s")
