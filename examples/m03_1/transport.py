"""Constant-road-speed force and interrupted acceleration on archived H curves."""

import math
from itertools import product

import numpy as np

from examples.capability.gears import K, R, Road

from .common import OUT, D, batch, digest, read, require, save, table, write

SHIFT = float(Road().coast(14851.2 / (14.3 * K), -0.25))
SETS = {
    "single14.3": ((14.3,), ()),
    "single15": ((15,), ()),
    "18-14.3": ((18, 14.3), (SHIFT,)),
    "18-14": ((18, 14), (118,)),
    "20-15": ((20, 15), (112,)),
    "dog": ((84 / 20 * 60 / 14, 80 / 24 * 60 / 14), (SHIFT,)),
    "planet": ((180 / 143 * 66 / 20 * 65 / 15, 66 / 20 * 65 / 15), (SHIFT,)),
    "three": ((22, 18, 14.3), (92, SHIFT)),
}
# Engineering priors only. Each column is an incremental package in kg.
PARTS = {
    "single": [
        (1, 2),
        (0.6, 1.1),
        (0.2, 0.55),
        (0, 0),
        (0, 0),
        (0.7, 1.7),
        (0.15, 0.45),
        (1.6, 3.6),
    ],
    "dog": [
        (1.7, 3.3),
        (0.7, 1.5),
        (0.25, 0.75),
        (0.25, 0.7),
        (0.2, 0.7),
        (0.9, 2.2),
        (0.2, 0.65),
        (1.6, 3.6),
    ],
    "planet": [
        (2.1, 4.5),
        (0.8, 1.9),
        (0.4, 1.1),
        (0.4, 1.2),
        (0.2, 0.8),
        (1.1, 2.5),
        (0.25, 0.75),
        (1.6, 3.6),
    ],
    "three": [
        (2.4, 4.8),
        (0.85, 1.9),
        (0.3, 0.95),
        (0.4, 1.1),
        (0.25, 0.85),
        (1.1, 2.8),
        (0.25, 0.8),
        (1.6, 3.6),
    ],
}


def hardware():
    rows = []
    for name, parts in PARTS.items():
        for j, tag in enumerate(("low", "high")):
            weights = {
                k: v[j]
                for k, v in zip(
                    [
                        "gears",
                        "shafts",
                        "bearings",
                        "selector",
                        "actuator",
                        "case",
                        "lube",
                        "final_drive",
                    ],
                    parts,
                    strict=True,
                )
            }
            motor = 6.9999 + (2.5, 6)[j]
            eta = (0.99, 0.965)[j] * (0.985, 0.955)[j] * (0.99, 0.975)[j]
            for gear in ("low", "high"):
                total = eta * (
                    (0.98, 0.95)[j] if name == "planet" and gear == "low" else 1.0
                )
                rows.append(
                    {
                        "layout": name,
                        "penalty": tag,
                        "gear": gear,
                        **weights,
                        "transmission_kg": sum(weights.values()),
                        "motor_kg": motor,
                        "motor_plus_drive_kg": motor + sum(weights.values()),
                        "efficiency": total,
                        "loss_at_30kw_w": 30000 * (1 - total),
                    }
                )
    return rows


def sync(pre, landing, j, delay, other):
    high, low = np.array([pre, landing]) * math.pi / 30
    t = delay - other
    energy = j * (high**2 - low**2) / 2
    return {
        "sync_s": round(t, 6),
        "feasible_time": t > 0,
        "energy_j": energy,
        "brake_nm": j * abs(high - low) / t if t > 0 else None,
        "absorb_kw": energy / t / 1000 if t > 0 else None,
    }


def tooth_checks():
    require(20 + 84 == 24 + 80 and 37 + 2 * 53 == 143, "tooth geometry")
    result = []
    for n in (3, 4, 5, 6):
        clearance = 90 * math.sin(math.pi / n) - 55
        result.append(
            {
                "planets": n,
                "equally_spaced": 180 % n == 0,
                "clearance_modules": clearance,
                "clear": clearance > 0,
            }
        )
    chains = []
    for z, reduction in [(14, 4.2), (14, 80 / 24), (15, 66 / 20)]:
        v = 0.0127 * z * 18884.37 / reduction / 60
        chains.append(
            {
                "driver": z,
                "input_reduction": reduction,
                "chain_m_s": v,
                "delta_tension_n": 30000 / v,
            }
        )
    return {
        "pitch_mm": 12.7,
        "planet_checks": result,
        "chain": chains,
        "teeth": {
            "dog": [20, 84, 24, 80, 14, 60],
            "planet": [37, 53, 143, 20, 66, 15, 65],
        },
    }


def geometry():
    rows = []
    for kind, n, z, r in [
        ("dog low", 20, 84, 1),
        ("dog high", 24, 80, 1),
        ("ring", 143, 37, 1),
        ("shared", 20, 66, 180 / 143),
    ]:
        for module in (1.0, 1.5):
            pitch = n * module
            speed = 18884.37 / r
            rows.append(
                {
                    "element": kind,
                    "module_mm": module,
                    "pitch_mm": pitch,
                    "center_mm": (n - 53 if kind == "ring" else n + z) * module / 2,
                    "pitch_m_s": pitch / 2000 * speed * math.pi / 30,
                    "tangent_n_30kw": 30000 / (pitch / 2000 * speed * math.pi / 30),
                }
            )
    return rows


def acceleration(
    points,
    name,
    start,
    goal,
    *,
    wheel=1.0,
    delay=0.25,
    mass=300.0,
    eta=0.93,
    inertia=0.0,
    rotating=0.0,
    mu=math.inf,
    share=1.0,
    grade=0.0,
    step=0.05,
):
    # Integrate each powered leg in dv. Only road load acts on the disconnected wheel.
    ratios, shifts = SETS[name]
    x, y = points
    t = 0.0
    v = start
    v10 = None
    road = Road(mass=mass)
    for k, ratio in enumerate(ratios):
        stop = min(goal, shifts[k] if k < len(shifts) else goal)
        if start >= stop:
            continue
        grid = np.linspace(v, stop, math.ceil((stop - v) / step) + 1)
        mid = (grid[1:] + grid[:-1]) * 0.5
        rpm = mid * K * ratio * wheel
        torque = np.interp(rpm, x, y, left=np.nan, right=np.nan)
        efficiency = eta[k] if isinstance(eta, tuple) else eta
        drive = np.minimum(
            torque * ratio * wheel / R * efficiency, mass * 9.81 * mu * share
        )
        net = drive - road.resistance(mid, grade)
        good = (
            (net > 0)
            & (grid[1:] * K * ratio * wheel <= x[-1])
            & (grid[1:] * K * ratio * wheel < 20000)
            & (grid[:-1] * K * ratio * wheel >= x[0])
        )
        count = int(np.count_nonzero(np.logical_and.accumulate(good)))
        equiv = mass + rotating + inertia * (ratio * wheel / R) ** 2
        ts = np.r_[t, t + np.cumsum(np.diff(grid)[:count] * equiv / net[:count] / 3.6)]
        if v10 is None and ts[-1] >= 10:
            v10 = float(np.interp(10, ts, grid[: count + 1]))
        if count != len(mid):
            return None, v10
        t = float(ts[-1])
        if stop == goal:
            return t, v10
        if v10 is None and t <= 10 < t + delay:
            v10 = float(road.coast(stop, (10 - t) * mass / (mass + rotating)))
        v = float(road.coast(stop, delay * mass / (mass + rotating)))
        t += delay
    return None, v10


def simulate(points, name, **params):
    a, _ = acceleration(points, name, 50, 90, **params)
    b, _ = acceleration(points, name, 80, 120, **params)
    t, v = acceleration(points, name, 50, 150, **params)
    return {
        "t50_90_s": a,
        "t80_120_s": b,
        "speed10_kmh": v,
        "t50_150_s": t,
        "beyond_10s": t > 10 if t else None,
    }


def force(points, name, speed):
    ratios, shifts = SETS[name]
    r = ratios[sum(speed >= s for s in shifts)]
    rpm = K * speed * r
    torque = np.interp(rpm, *points, left=np.nan, right=np.nan)
    return rpm, float(torque * r * 0.93 / R) if rpm < 20000 and np.isfinite(
        torque
    ) else None


def breakeven(points, name, field, low, high):
    target = acceleration(points, "single14.3", 50, 90)[0]
    if target is None:
        return None

    def diff(x):
        t = acceleration(points, name, 50, 90, **{field: x})[0]
        return t - target if t else math.inf

    if diff(low) * diff(high) > 0:
        return None
    for _ in range(32):
        mid = (low + high) / 2
        if (diff(mid) > 0) == (field == "mass"):
            high = mid
        else:
            low = mid
    return mid


def performance(name, points):
    rows = []
    for gear in SETS:
        high = SETS[gear][0][-1]
        for scale, dt in product((0.99, 1.0, 1.01), (0.1, 0.25, 0.5)):
            if not SETS[gear][1] and dt != 0.25:
                continue
            rpm = 150 * K * scale * high
            rows.append(
                {
                    "curve": name,
                    "layout": gear,
                    "wheel_factor": scale,
                    "delay_s": dt,
                    "rpm150": rpm,
                    "margin150": 20000 - rpm,
                    "margin_plus2": 20000 - 1.02 * rpm,
                    "margin_growth": 20000 - rpm / 1.015,
                    "cruise_kw": Road().kw(120),
                    "pull50_nominal_n": force(points, gear, 50)[1],
                    **simulate(points, gear, wheel=scale, delay=dt),
                }
            )
    return rows


def landing_rows():
    for gear, (ratios, changes) in SETS.items():
        for k, speed in enumerate(changes):
            for scale, dt in product((0.99, 1.0, 1.01), (0.1, 0.25, 0.5)):
                pre = K * scale * speed * ratios[k]
                after = float(Road().coast(speed, dt))
                receive = K * scale * after * ratios[k + 1]
                for j, other in product((0.001, 0.003, 0.006), (0.0, 0.06, 0.12, 0.20)):
                    proof = sync(pre, receive, j, dt, other)
                    p = proof["absorb_kw"]
                    yield {
                        "gear": gear,
                        "shift": k + 1,
                        "wheel_factor": scale,
                        "delay_s": dt,
                        "shift_kmh": speed,
                        "post_kmh": after,
                        "pre_rpm": pre,
                        "landing_rpm": receive,
                        "m02_delta_rpm": receive - 14851.2,
                        "margin_plus2": 20000 - 1.02 * pre,
                        "inertia": j,
                        "other_s": other,
                        **proof,
                        **{
                            f"regen_{kw}kw": p <= kw if p is not None else None
                            for kw in (0, 10, 30)
                        },
                    }


def plots(root, all_points):
    from matplotlib import pyplot as plt

    fig, axes = plt.subplots(3, 1, figsize=(10, 10), layout="constrained")
    fig.suptitle(
        "H-7.0   /   295 V   /   archived torque interpolation", fontweight="bold"
    )
    for i, (gear, c) in enumerate(
        zip(
            ["single14.3", "single15", "18-14.3", "18-14", "20-15", "three", "dog"],
            [
                "#343434",
                "#999620",
                "#00845e",
                "#aa397d",
                "#b44212",
                "#826020",
                "#58406e",
            ],
            strict=True,
        )
    ):
        ratios, shifts = SETS[gear]
        for j, r in enumerate(ratios):
            v = np.linspace(([50, *shifts][j]), ([*shifts, 150][j]), 241)
            for a, (key, pts) in zip(axes, all_points.items(), strict=False):
                rpm = K * v * r
                a.plot(
                    v,
                    np.interp(rpm, *pts, left=np.nan, right=np.nan) * r * 0.93 / R,
                    c=c,
                    ls="--" if i % 2 else "-",
                )
            axes[-1].plot(
                v,
                K * v * r,
                c=c,
                ls="--" if i % 2 else "-",
                label=gear if j == 0 else None,
            )
    for a, lab in zip(
        axes, ["Fast model (N)", "Coupled samples (N)", "Motor rpm"], strict=True
    ):
        a.set_ylabel(lab)
        a.grid(alpha=0.2)
        a.set_xlim(50, 150)
    axes[-1].set_xlabel(
        "Road speed (km/h)   ·   gaps indicate missing coverage or shifts"
    )
    axes[-1].axhline(20000, lw=0.8, c="black")
    axes[-1].legend(ncol=4, fontsize=8, loc="lower right")
    fig.savefig(root / "drives.png", dpi=145)
    plt.close(fig)


def run(root):
    from .legacy import curve, reproduce

    report = reproduce()
    old = report.pop("rows")
    save(root / "replay.csv", old)
    write(root / "legacy.json", report)
    curves = {}
    for name in ("refined", "coupled"):
        vals = curve(name)
        curves[name] = np.array(sorted(vals.items())).T
    cases = []
    for name, points in curves.items():
        cases.extend(performance(name, points))
    for bus in [300, 355]:
        vals = sorted(
            (float(r["rpm"]), float(r["shaft_nm"]))
            for r in table(D / "refined.csv")
            if r["id"] == "H-7.0" and int(r["bus"]) == bus and r["shaft_nm"]
        )
        if vals:
            cases.extend(
                r
                for r in performance("fast" + str(bus), np.array(vals).T)
                if r["wheel_factor"] == 1 and r["delay_s"] == 0.25
            )
    save(root / "cases.csv", cases)
    require(
        all(
            abs(float(oldrow["speed10_kmh"]) - new["speed10_kmh"]) < 0.002
            for oldrow, new in zip(
                [x for x in old if x["variant"] == "nominal"],
                [
                    x
                    for name in ("refined", "coupled")
                    for gear in ("single15", "20-15", "18-14", "single14.3", "18-14.3")
                    for x in cases
                    if x["curve"] == name
                    and x["layout"] == gear
                    and x["delay_s"] == 0.25
                    and x["wheel_factor"] == 1
                ],
                strict=True,
            )
        ),
        "nominal regression",
    )
    save(root / "hardware.csv", hardware())
    write(root / "assembly.json", tooth_checks())
    save(root / "teeth.csv", geometry())
    save(root / "landings.csv", landing_rows())
    sens = []
    wheels = []
    gaps = []
    penalties = []
    ids = {}
    h = next(q for q in read(D / "motors.json") if q["id"] == "H-7.0")
    for gear, (ratios, shifts) in SETS.items():
        ids[gear] = digest(
            [
                h,
                gear,
                ratios,
                tooth_checks()["teeth"].get(gear),
                read(D / "m01/manifest.json")["bridge"],
            ]
        )
        arch = gear if gear in PARTS else "single" if len(ratios) == 1 else "dog"
        for name, points in curves.items():
            for speed in (20, 30, *range(50, 151, 2)):
                rpm, f = force(points, gear, speed)
                wheels.append(
                    {
                        "layout": gear,
                        "curve": name,
                        "kmh": speed,
                        "rpm": rpm,
                        "force_n": f,
                        "net_grade10_n": f - Road().resistance(speed, 0.1)
                        if f
                        else None,
                    }
                )
            for k, s in enumerate(shifts):
                for dt in (0.1, 0.25, 0.5):
                    v = Road().coast(s, dt)
                    a = (
                        np.interp(K * s * ratios[k], *points, left=np.nan, right=np.nan)
                        * ratios[k]
                        * 0.93
                        / R
                    )
                    b = (
                        np.interp(
                            K * v * ratios[k + 1], *points, left=np.nan, right=np.nan
                        )
                        * ratios[k + 1]
                        * 0.93
                        / R
                    )
                    gaps.append(
                        {
                            "layout": gear,
                            "curve": name,
                            "shift": k + 1,
                            "delay_s": dt,
                            "before_n": a if np.isfinite(a) else None,
                            "after_n": b if np.isfinite(b) else None,
                            "change_pct": 100 * (b / a - 1)
                            if np.isfinite(a + b)
                            else None,
                            "interrupted_force_n": 0,
                        }
                    )
            for penalty, j, rot, mu, share in [
                ("low", 0.001, 0, 1.1, 0.8),
                ("high", 0.006, 30, 0.6, 0.5),
            ]:
                lo, hi = [
                    r
                    for r in hardware()
                    if r["layout"] == arch and r["penalty"] == penalty
                ]
                weight = lo["motor_plus_drive_kg"]
                mass = 300 + weight - 18
                eta = tuple([lo["efficiency"]] * (len(ratios) - 1) + [hi["efficiency"]])
                sens.append(
                    {
                        "layout": gear,
                        "curve": name,
                        "penalty": penalty,
                        "mass_kg": mass,
                        "rotating_kg": rot,
                        "j": j,
                        "traction_cap_n": mass * 9.81 * mu * share,
                        "cruise_kw": Road(eta=eta[-1], mass=mass).kw(120),
                        **simulate(
                            points,
                            gear,
                            mass=mass,
                            eta=eta,
                            inertia=j,
                            rotating=rot,
                            mu=mu,
                            share=share,
                        ),
                    }
                )
            if gear in ("dog", "planet", "three"):
                penalties.append(
                    {
                        "layout": gear,
                        "curve": name,
                        "total_mass_equal90_kg": breakeven(
                            points, gear, "mass", 300, 600
                        ),
                        "efficiency_equal90": breakeven(
                            points, gear, "eta", 0.45, 0.93
                        ),
                    }
                )
    save(root / "sensitivity.csv", sens)
    save(root / "pull.csv", wheels)
    save(root / "gaps.csv", gaps)
    save(root / "break_even.csv", penalties)
    write(
        root / "layouts.json",
        {
            "motor": h,
            "layout_hash": ids,
            "ratios_shifts": SETS,
            "duty": digest(read(OUT / "duty.json")),
        },
    )
    plots(root, curves)
    print(len(old), len(cases), Road().kw(120))


if __name__ == "__main__":
    run(batch())
