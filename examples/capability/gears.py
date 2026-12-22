"""Screen ratio sets on the same motor at all three buses. Speeds in km/h."""

import math
from dataclasses import dataclass
from itertools import combinations

import numpy as np

from .models import BUSES, OUT, read, save
from .screen import path

K = 1326 / 150
R = 150 / 3.6 * 30 / (math.pi * 1326)
G = 9.81
V = np.arange(40, 150.01, 0.25)
SH = np.arange(52, 149, 2)
RAT = np.arange(9, 45)
INDEX = {r: i for i, r in enumerate(RAT)}
SETS = {
    n: np.array([x[::-1] for x in combinations(range(len(RAT)), n) if RAT[x[0]] <= 15]) for n in [1, 2, 3]
}


@dataclass(frozen=True)
class Road:
    mass: float = 300
    eta: float = 0.93
    cda: float = 0.55
    shift: float = 0.25
    rho: float = 1.20
    crr: float = 0.015
    ceiling: float = 20000

    def resistance(self, v, grade=0):
        return (
            self.mass * G * (self.crr + grade) / math.hypot(1, grade)
            + 0.5 * self.rho * self.cda * (v / 3.6) ** 2
        )

    def kw(self, v):
        return self.resistance(v) * v / 3.6 / self.eta / 1000

    def coast(self, v, dt=None):
        a, b = self.crr * G, 0.5 * self.rho * self.cda / self.mass
        return (
            3.6
            * math.sqrt(a / b)
            * np.tan(
                np.arctan(v / 3.6 * math.sqrt(b / a)) - math.sqrt(a * b) * (self.shift if dt is None else dt)
            )
        )


def interpolate(data, rpm):
    x = np.array([r["rpm"] for r in data])
    y = np.array([r.get("shaft_nm", np.nan) for r in data])
    if np.any(np.diff(x) <= 0) or len({(r["id"], r["bus"]) for r in data}) != 1:
        raise ValueError("mixed curve")
    return np.where(np.asarray(rpm) < 20000, np.interp(rpm, x, y, left=np.nan, right=np.nan), np.nan)


def force(data, r, v, road):
    return np.where(v * K * r < road.ceiling, interpolate(data, v * K * r) * r * road.eta / R, np.nan)


def table(data, road):
    f = force(data, RAT[:, None], V, road)
    net = f - road.resistance(V)
    seconds = np.divide(road.mass, net, out=np.full_like(f, np.inf), where=net > 0)
    # From 40 km/h to each speed. A missing sample breaks the reachable interval.
    times = np.c_[np.zeros(len(RAT)), np.cumsum((seconds[:, 1:] + seconds[:, :-1]) * 0.125 / 3.6, axis=1)]

    def pick(v):
        return np.array([np.interp(v, V, t) for t in times])

    starts = pick(50)
    ends = pick(150)
    pre = pick(SH)
    post = pick(road.coast(SH))
    with np.errstate(invalid="ignore"):
        transition = pre[:, None, :] + road.shift - post[None, :, :]
    transition[~np.isfinite(transition)] = np.inf
    return starts, ends, transition, times


def options(tab, n):
    start, end, tr, _ = tab
    combos = SETS[n]
    with np.errstate(invalid="ignore"):
        base = end[combos[:, -1]] - start[combos[:, 0]]
    base[~np.isfinite(base)] = np.inf
    shifts = []
    if n == 2:
        a = tr[combos[:, 0], combos[:, 1]]
        shifts = [SH[a.argmin(axis=1)]]
        base += a.min(axis=1)
    if n == 3:
        i, j, k = combos.T
        # Prefix minimum for every possible second shift. Require 6 km/h separation.
        a = tr[i, j, :-3]
        prefix = np.minimum.accumulate(a, axis=1)
        total = prefix + tr[j, k, 3:]
        second = total.argmin(axis=1)
        first = np.where(np.arange(a.shape[1]) <= second[:, None], a, np.inf).argmin(axis=1)
        shifts = [SH[first], SH[second + 3]]
        base += total.min(axis=1)
    base[~np.isfinite(base)] = np.inf
    return base, shifts


def legs(ratios, shifts, road, initial, final):
    idx = sum(s <= initial for s in shifts)
    v = initial
    for i in range(idx, len(ratios)):
        end = min(final, shifts[i]) if i < len(shifts) else final
        yield ratios[i], v, end
        if end == final:
            break
        v = float(road.coast(end))


def elapsed(tab, ratios, shifts, road, initial, final):
    total = 0
    for r, v, end in legs(ratios, shifts, road, initial, final):
        t = tab[3][INDEX[r]]
        left, right = np.interp([v, end], V, t)
        if not math.isfinite(left + right):
            return None
        total += right - left + (road.shift if end < final else 0)
    return float(total)


def at_ten(tab, ratios, shifts, road):
    remaining = 10
    for r, v, end in legs(ratios, shifts, road, 50, 150):
        t = tab[3][INDEX[r]]
        start, finish = np.interp([v, end], V, t)
        if not math.isfinite(start):
            return None
        if start + remaining <= finish:
            valid = np.isfinite(t)
            if start + remaining > t[valid][-1]:
                return None
            return float(np.interp(start + remaining, t[valid], V[valid]))
        remaining -= finish - start
        if end == 150:
            return 150.0
        if remaining < road.shift:
            return float(road.coast(end, remaining))
        remaining -= road.shift


def number(x):
    return float(x) if math.isfinite(x) else None


def describe(data, tab, ratios, shifts, road):
    pull = lambda r, v: float(force(data, r, v, road))
    t = lambda a, b: elapsed(tab, ratios, shifts, road, a, b)
    first, last = ratios[0], ratios[-1]
    coast = [float(road.coast(s)) for s in shifts]
    changes = [
        {
            "at": s,
            "after": c,
            "pre_rpm": ratios[i] * K * s,
            "post_rpm": ratios[i + 1] * K * c,
            "pre_n": number(pull(ratios[i], s)),
            "post_n": number(pull(ratios[i + 1], c)),
        }
        for i, (s, c) in enumerate(zip(shifts, coast))
    ]
    # 10 km/h is only a moving proxy for acceleration. Static torque remains unknown.
    t150 = t(50, 150)
    return {
        "bus": data[0]["bus"],
        "id": data[0]["id"],
        "ratios": ratios,
        "shifts": shifts,
        "changes": changes,
        "moving_g": number((pull(first, 10) - road.resistance(10)) / (G * road.mass)),
        "grade20_margin_n": number(pull(first, 10) - road.resistance(10, 0.20)),
        "force50_n": number(pull(first, 50)),
        "rpm150": 150 * K * last,
        "margin150_n": number(pull(last, 150) - road.resistance(150)),
        "cruise_kw": road.kw(120),
        "t50_90": t(50, 90),
        "t80_120": t(80, 120),
        "t50_150": t150,
        "beyond10": max(0, t150 - 10) if t150 is not None else None,
        "v10": at_ten(tab, ratios, shifts, road),
    }


def optimize(m, road=Road(), curves=None):
    if curves is None:
        curves = [read(path(m, b)) for b in BUSES]
    tabs = [table(d, road) for d in curves]
    result = []
    for n in SETS:
        opts = [options(t, n) for t in tabs]
        scores = np.stack([o[0] for o in opts])
        # Choose one set minimizing worst transit time, then compare a 355-only choice.
        choices = {"all": scores.max(axis=0).argmin(), "355-only": scores[-1].argmin()}
        for fixed in [[12], [14]] if n == 1 else [[21, 14]] if n == 2 else []:
            choices["baseline-" + str(fixed[0])] = np.flatnonzero((RAT[SETS[n]] == fixed).all(axis=1))[0]
        for method, index in choices.items():
            if method == "all" and not np.isfinite(scores[:, index]).all():
                # No ratio set has a complete 50–150 trajectory on all three buses.
                continue
            if method == "355-only" and not np.isfinite(scores[-1, index]):
                continue
            ratios = RAT[SETS[n][index]].tolist()
            for i, data in enumerate(curves):
                schedule = (
                    i if np.isfinite(scores[i, index]) else int(np.argmax(np.isfinite(scores[:, index])))
                )
                shifts = [int(x[index]) for x in opts[schedule][1]]
                row = describe(data, tabs[i], ratios, shifts, road)
                if math.isfinite(scores[i, index]) and not math.isclose(
                    row["t50_150"], scores[i, index], abs_tol=1e-7
                ):
                    raise ValueError("inconsistent shift accounting")
                result.append(
                    dict(
                        row,
                        method=method,
                        kg=m["kg"],
                        n=n,
                        optimized=bool(np.isfinite(scores[:, index]).all()),
                    )
                )
    return result


def run():
    rows = []
    for m in read(OUT / "motors.json"):
        if "rejected" not in m:
            for b in BUSES:
                if not path(m, b).exists():
                    raise ValueError("unfinished screen")
            rows.extend(optimize(m))
    save(OUT / "gearbox.json", rows)
    for n in SETS:
        r = [x for x in rows if x["method"] == "all" and x["n"] == n and x["bus"] == 295 and x["optimized"]]
        for bound in [7, 10]:
            best = min((x for x in r if x["kg"] <= bound), key=lambda x: x["t50_150"], default={})
            print(bound, n, {k: best[k] for k in ("id", "ratios", "shifts", "t50_150", "v10") if k in best})


if __name__ == "__main__":
    run()
