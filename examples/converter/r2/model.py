"""Local coenergy charts. Keep a fixed chart for every derivative, including torque."""

import math
from dataclasses import dataclass

import numpy as np

PITCH = math.pi / 3
OMEGA = 18961.8 * math.pi / 30


@dataclass
class Chart:
    """A positive tangent plus one saturating mode along the missing secant flux."""

    center: np.ndarray
    tangent: np.ndarray
    residual: np.ndarray
    scale: float
    rate: float
    direction: np.ndarray
    curvature: float

    @classmethod
    def fit(cls, anchor, neighbor=None):
        a = np.array(anchor["amps"])
        L = np.array(anchor["h"])
        if np.max(abs(L - L.T)) > 1e-11 or np.linalg.eigvalsh(L).min() <= 1e-6:
            raise ValueError("invalid field tangent")
        L = (L + L.T) / 2
        v = np.array(anchor["psi"]) - L @ a
        scale = v @ a
        if not scale > 0:
            raise ValueError("nonpositive saturation energy")
        chart = cls(a, L, v, scale, 0.0, np.zeros(4), 0.0)
        chart.rate = anchor["nm"] / chart.base(a)[0]
        if neighbor is not None:
            b = np.array(neighbor["amps"])
            d = b - a
            chart.direction = d / np.linalg.norm(d)
            dv = (b @ chart.direction) ** 2 - (a @ chart.direction) ** 2
            chart.curvature = (neighbor["nm"] / chart.base(b)[0] - chart.rate) / dv
        return chart

    def base(self, i):
        """Integrate an odd saturating flux. Its slope reaches zero at |s|=1."""
        v = self.residual
        s = i @ v / self.scale
        t = abs(s)
        if t < 1:
            area = t * t * (1 - t / 3)
            g = s * (2 - t)
            slope = 2 * (1 - t)
        else:
            area = t - 1 / 3
            g = math.copysign(1.0, s)
            slope = 0.0
        L = self.tangent
        return 0.5 * i @ L @ i + self.scale * area, L @ i + v * g, L + np.outer(v, v) * (slope / self.scale)

    def state(self, i, delta=0.0):
        """W, dW/di, d²W/di² and dW/dθ. delta in mechanical radians."""
        w, p, h = self.base(i)
        d = self.direction
        k = self.rate + self.curvature * ((i @ d) ** 2 - (self.center @ d) ** 2)
        z = math.sin(6 * delta) / 6
        f = math.exp(z * k)
        grad = 2 * z * self.curvature * (i @ d) * d
        extra = (
            np.outer(p, grad)
            + np.outer(grad, p)
            + w * (np.outer(grad, grad) + 2 * z * self.curvature * np.outer(d, d))
        )
        return f * w, f * (p + w * grad), f * (h + extra), w * f * k * math.cos(6 * delta)


def ring(charts, theta, i):
    """Periodic convex blend of the uniformly spaced loaded charts, for the all-off check."""
    step = PITCH / len(charts)
    t = theta / step
    n = math.floor(t)
    u = t - n
    a = charts[n % len(charts)].state(i, u * step)
    b = charts[(n + 1) % len(charts)].state(i, (u - 1) * step)
    f = u * u * (3 - 2 * u)
    w, p, h, tau = [(1 - f) * x + f * y for x, y in zip(a, b, strict=True)]
    return w, p, h, tau + 6 * u * (1 - u) * (b[0] - a[0]) / step


def off_pitch(charts, dt, resistance):
    """Blocked AHB complementarity. Retain flux across steps, including at zero current."""
    i = np.zeros(4)
    psi = np.zeros(4)
    duration = PITCH / OMEGA
    low = np.inf
    peaks = np.zeros(3)
    returned = 0.0
    for n in range(math.ceil(duration / dt)):
        t = min((n + 1) * dt, duration)
        step = t - n * dt
        target = psi + step * (-297 - 0.5 * resistance * i)
        trial = i.copy()
        for _ in range(16):
            _, p, h, tau = ring(charts, t * OMEGA, trial)
            rhs = target - p - 0.5 * step * resistance * trial
            blocked = (trial == 0) & (rhs <= 0)
            if np.max(abs(np.where(blocked, 0, rhs))) < 1e-14:
                break
            A = h + 0.5 * step * resistance * np.eye(4)
            A[blocked] = np.eye(4)[blocked]
            rhs[blocked] = 0.0
            trial = np.maximum(trial + np.linalg.solve(A, rhs), 0)
        else:
            raise ValueError("blocked solve did not converge")
        returned += 295 * step * (i + trial).sum() / 2
        i, psi = trial, p
        peaks = np.maximum(peaks, [np.max(abs(p)), abs(tau), np.max(abs(i))])
        low = min(low, np.linalg.eigvalsh(h)[0])
    return {
        "step_ns": dt * 1e9,
        "pitch_us": duration * 1e6,
        "off_flux_wb_turn": peaks[0],
        "off_nm": peaks[1],
        "off_current_a": peaks[2],
        "off_return_j": returned,
        "min_eigen_uh": low * 1e6,
    }


def verdict(values, limits):
    """A measured miss takes priority over missing evidence."""
    if any(
        np.isfinite(v) and (v <= limits[k] if k == "min_eigen_uh" else v > limits[k])
        for k, v in values.items()
        if k in limits and v is not None
    ):
        return "miss"
    if any(values.get(k) is None or not np.isfinite(values[k]) for k in limits):
        return "unresolved"
    return "pass"
