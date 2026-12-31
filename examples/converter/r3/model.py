"""Periodic scalar coenergy interpolant for static samples. Angles are mechanical radians."""

import math
from dataclasses import dataclass

import numpy as np

PITCH = math.pi / 3
OMEGA = 18961.8 * math.pi / 30


def vector_pair(a, b):
    v = np.asarray(b) - a
    return v / np.linalg.norm(v)


def coefficients(fields, loaded):
    """Freeze only measured knots. Neither the blind nor the known probes enter this function."""
    groups = {}
    for row in fields + loaded:
        groups.setdefault(row["tick"], []).append(row)
    slices = []
    for tick, rows in sorted(groups.items()):
        # In a common-angle pair, fit longitudinally along the segment.
        u = (
            vector_pair(rows[0]["amps"], rows[1]["amps"])
            if len(rows) > 1
            else vector_pair(np.zeros(4), rows[0]["amps"])
        )
        knots = []
        for r in sorted(rows, key=lambda row: u @ row["amps"]):
            i = np.asarray(r["amps"])
            H = np.asarray(r["h"])
            if abs(H - H.T).max() > 1e-11:
                raise ValueError("non-reciprocal tangent")
            H = 0.5 * (H + H.T)
            if not knots:
                knots.append(
                    {"q": 0.0, "i": np.zeros(4), "h": H, "p": np.zeros(4), "w": 0.0, "tau": 0.0, "slope": 0.0}
                )
            a = knots[-1]
            p = np.asarray(r["psi"])
            d = i - a["i"]
            if u @ d < 1:
                raise ValueError("unresolved longitudinal spacing")
            # Integral of the cubic Hermite linkage on the segment, with zero as the common datum.
            w = a["w"] + 0.5 * d @ (p + a["p"]) + d @ (a["h"] - H) @ d / 12
            knots.append({"q": u @ i, "i": i, "h": H, "p": p, "w": w, "tau": r["nm"], "slope": 0.0})
        # One angular derivative at each current knot. The pair shares its measured secant.
        for j in range(1, len(knots)):
            first, last = (
                (knots[-2], knots[-1]) if len(rows) > 1 and j >= len(knots) - 2 else (knots[j - 1], knots[j])
            )
            knots[j]["slope"] = (last["tau"] - first["tau"]) / (last["q"] - first["q"])
        slices.append({"tick": tick, "axis": u, "knots": knots})
    return slices


def quintic(s):
    """Endpoint value, first and second derivative basis, with their first two derivatives."""
    c = 1 - s
    return (
        np.array([c**3 * (1 + 3 * s + 6 * s * s), s * c**3 * (1 + 3 * s), 0.5 * s * s * c**3]),
        np.array([-30 * s * s * c * c, c * c * (1 + 2 * s - 15 * s * s), s * c * c * (1 - 2.5 * s)]),
        np.array([-60 * s * c * (1 - 2 * s), -12 * s * c * (3 - 5 * s), c * (1 - 8 * s + 10 * s * s)]),
    )


def angular(s):
    """Seventh degree value and slope basis. Second and third derivatives vanish at the ends."""
    c = 1 - s
    return (
        c**4 * (1 + 4 * s + 10 * s * s + 20 * s**3),
        s * c**4 * (1 + 4 * s + 10 * s * s),
        -140 * s**3 * c**3,
        c**3 * (1 + 3 * s + 6 * s * s - 70 * s**3),
    )


@dataclass
class Slice:
    axis: np.ndarray
    knots: list

    def __post_init__(self):
        self.outer = np.outer(self.axis, self.axis)
        self.transverse = np.eye(4) - self.outer

    def evaluate(self, i):
        u = self.axis
        direction = -1 if u @ i < 0 else 1
        x = i * direction
        q = u @ x
        last = self.knots[-1]
        # The continuation is used for two-sided derivatives at the outermost sample.
        if q > last["q"]:
            z = x - last["i"]
            h = last["h"]
            w = last["w"] + z @ last["p"] + 0.5 * z @ h @ z
            t = last["tau"] + last["slope"] * (q - last["q"])
            return (w, direction * (last["p"] + h @ z), h), (
                t,
                direction * last["slope"] * u,
                np.zeros_like(h),
            )
        k = next(j for j in range(1, len(self.knots)) if q <= self.knots[j]["q"])
        a, b = self.knots[k - 1 : k + 1]
        length = b["q"] - a["q"]
        W = T = 0.0
        grad = np.zeros(4)
        jac = np.zeros((4, 4))
        tq = tqq = 0.0
        P = self.transverse
        for node, span in ((a, length), (b, -length)):
            s = (q - node["q"]) / span
            v, d, dd = quintic(s)
            z = P @ (x - node["i"])
            h = node["h"]
            p = node["p"]
            # Transverse Taylor expansion for the three boundary conditions on coenergy.
            vals = np.array(
                [node["w"] + p @ z + 0.5 * z @ h @ z, span * (u @ (p + h @ z)), span**2 * (u @ h @ u)]
            )
            first = P @ (p + h @ z)
            second = span * (P @ h @ u)
            W += v @ vals
            grad += v[0] * first + v[1] * second + (d @ vals / span) * u
            cross = np.outer(u, (d[0] * first + d[1] * second) / span)
            jac += v[0] * (P @ h @ P) + cross + cross.T + (dd @ vals / span**2) * self.outer
            angular_data = np.array([node["tau"], span * node["slope"]])
            T += v[:2] @ angular_data
            tq += d[:2] @ angular_data / span
            tqq += dd[:2] @ angular_data / span**2
        return (W, direction * grad, jac), (T, direction * tq * u, tqq * self.outer)


class Potential:
    def __init__(self, params):
        self.knots = np.array([r["tick"] * PITCH / 208 for r in params] + [PITCH])
        self.slices = [
            Slice(
                np.asarray(r["axis"]),
                [{k: np.array(v) if isinstance(v, list) else v for k, v in a.items()} for a in r["knots"]],
            )
            for r in params
        ]

    def state(self, theta, i):
        """Return W, ∇i W, ∇²i W, ∂θ W. Use this path for zero, loaded and probe states."""
        x = theta % PITCH
        k = min(len(self.slices) - 1, np.searchsorted(self.knots, x, side="right") - 1)
        length = self.knots[k + 1] - self.knots[k]
        energy = [0.0, np.zeros(4), np.zeros((4, 4))]
        torque = 0.0
        for j, span in ((k, length), (k + 1, -length)):
            s = (x - self.knots[j]) / span
            v, m, d, dm = angular(s)
            base, rate = self.slices[j % len(self.slices)].evaluate(i)
            for n in range(3):
                energy[n] += v * base[n] + m * span * rate[n]
            torque += d * base[0] / span + dm * rate[0]
        return *energy, torque
