"""Evaluate the single published-data candidate. No solver inputs or worker APIs."""

import numpy as np

from .model import OMEGA, PITCH, vector_pair

EPS = np.finfo(float).eps


def sample(model, theta, i):
    w, p, h, t = model.state(theta, i)
    active = i > 0
    return {
        "joule": w,
        "psi": p,
        "h": h,
        "nm": t,
        "min_uh": np.linalg.eigvalsh(h)[0] * 1e6,
        "active_h": h[np.ix_(active, active)],
        "active_min_uh": np.linalg.eigvalsh(h[np.ix_(active, active)])[0] * 1e6 if any(active) else None,
    }


def central(model, theta, i, a, r):
    def diff(x, y, step):
        return (x - y) / (2 * step), 32 * EPS * np.maximum(abs(x), abs(y)) / step

    g = []
    jac = []
    for d in np.eye(4) * a:
        left = model.state(theta, i - d)
        right = model.state(theta, i + d)
        g.append(diff(right[0], left[0], a))
        jac.append(diff(right[1], left[1], a))
    torque = diff(model.state(theta + r, i)[0], model.state(theta - r, i)[0], r)
    return np.array(g).T, np.array(jac).transpose(1, 2, 0), np.array(torque)


class Audit:
    def __init__(self, model, plan, limits):
        self.model = model
        self.plan = plan
        self.limits = limits
        self.worst = {}
        self.misses = set()
        self.unknown = set()
        self.count = 0

    def metric(self, key, value, where, uncertainty=0.0, limit=None, lower=False):
        threshold = self.limits[key] if limit is None else limit
        conservative = value - uncertainty if lower else value + uncertainty
        if not np.isfinite(conservative):
            self.unknown.add(key)
            return
        margin = conservative - threshold if lower else threshold - conservative
        if margin < self.worst.get(key, {}).get("margin", np.inf):
            self.worst[key] = {
                "value": value,
                "uncertainty": uncertainty,
                "margin": margin,
                "limit": threshold,
                "at": where,
            }
        if margin < 0 or (lower and margin == 0):
            failed = value + uncertainty <= threshold if lower else value - uncertainty > threshold
            (self.misses if failed else self.unknown).add(key)

    def check(self, label, tick, i, reference=None):
        self.count += 1
        theta = tick * PITCH / 208
        s = sample(self.model, theta, i)
        roundoff = 128 * EPS * np.max(abs(s["h"])) * 1e6
        self.metric("min_eigen_uh", s["min_uh"], label, roundoff, lower=True)
        if s["active_min_uh"] is not None:
            self.metric("active_uh", s["active_min_uh"], label, roundoff, limit=1.0, lower=True)
        self.metric("symmetry_h", abs(s["h"] - s["h"].T).max(), label)
        coarse, fine = [
            central(self.model, theta, i, a, r)
            for a, r in zip(self.plan["fd_a"], self.plan["fd_rad"], strict=True)
        ]
        for k, field, wide, narrow in zip(
            ("gradient_wb_turn", "jacobian_error_h", "derivative_nm"),
            ("psi", "h", "nm"),
            coarse,
            fine,
            strict=True,
        ):
            err = np.max(abs(narrow[0] - s[field]))
            uncertainty = np.max(abs(narrow[0] - wide[0]) + narrow[1])
            self.metric(k, err, label, uncertainty)
        if reference is not None:
            s["delta_psi"] = s["psi"] - reference["psi"]
            s["delta_nm"] = s["nm"] - reference["nm"]
            self.metric("flux_wb_turn", abs(s["delta_psi"]).max(), label)
            self.metric("torque_equivalent_w", abs(s["delta_nm"]) * OMEGA, label)
        return s

    def work(self, label, i, j, a, b):
        d = j - i
        work = d @ (b["psi"] - a["psi"])
        denom = d @ d
        tol = 128 * EPS * np.sum(abs(d) * (abs(a["psi"]) + abs(b["psi"])))
        self.metric("directional_uh", work / denom * 1e6, label, tol / denom * 1e6, limit=1.0, lower=True)
        return {
            "work_uj": work * 1e6,
            "threshold_uj": denom,
            "resolution_uj": tol * 1e6,
            "secant_uh": work / denom * 1e6,
        }

    def angular_join(self, label, tick, i):
        # Both intervals must converge to the same knot, including the periodic wrap.
        x = tick * PITCH / 208
        rows = []
        for sign in (-1, 1):
            rows.append([self.model.state(x + sign * 1e-7 / n, i) for n in (1, 2, 4)])
        for j, (key, limit) in enumerate(zip(("W", "psi", "H", "torque"), self.plan["jump"], strict=True)):
            left, right = [(s[0][j] - 6 * s[1][j] + 8 * s[2][j]) / 3 for s in rows]
            self.metric("angular_jump_" + key, np.max(abs(left - right)), label, limit=limit)

    def boundary(self, label, tick, i, d):
        self.angular_join(label, tick, i)
        rows = []
        for step in self.plan["side_steps_a"]:
            left, right = i - step * d, i + step * d
            tag = f"{label} ±{step} A"
            a = self.check(tag + " left", tick, left)
            b = self.check(tag + " right", tick, right)
            rows.append({"step_a": step, "left": a, "right": b, **self.work(tag, left, right, a, b)})
        # One-sided quadratic extrapolations check the actual branches with independent evaluations.
        sides = []
        for sign in (-1, 1):
            sides.append([self.model.state(tick * PITCH / 208, i + sign * d * step / n) for n in (1, 2, 4)])
        jump = []
        for j, (key, limit) in enumerate(zip(("W", "psi", "H", "torque"), self.plan["jump"], strict=True)):
            l, r = [(s[0][j] - 6 * s[1][j] + 8 * s[2][j]) / 3 for s in sides]
            gap = np.max(abs(l - r))
            self.metric("jump_" + key, gap, label, limit=limit)
            jump.append(gap)
        return {"center_a": i, "direction": d, "sides": rows, "jump": jump}

    def segment(self, a, b):
        tick = a["tick"]
        name = a["label"].rsplit("-", 1)[0]
        x, y = np.array(a["amps"]), np.array(b["amps"])
        d = vector_pair(x, y)
        grid = np.linspace(x, y, self.plan["intervals"] + 1)
        traversals = []
        for tag, pts in (("forward", grid), ("reverse", grid[::-1])):
            path = []
            for j, i in enumerate(pts):
                label = f"{name}.{tag}.{j}"
                s = self.check(label, tick, i)
                if j:
                    s.update(self.work(label, pts[j - 1], i, path[-1], s))
                path.append(s)
            traversals.append(path)
        for j, (l, r) in enumerate(zip(traversals[0], traversals[1][::-1], strict=True)):
            for k in ("joule", "psi", "h", "nm"):
                self.metric("reversal_" + k, np.max(abs(l[k] - r[k])), f"{name}.{j}", limit=1e-12)
        points = {"start": x, "mid": (x + y) / 2, "end": y}
        return {
            "name": name,
            "tick": tick,
            "span_a": np.linalg.norm(y - x),
            "path": traversals[0],
            "boundaries": {k: self.boundary(name + "." + k, tick, i, d) for k, i in points.items()},
        }

    def off(self, ns, R, guard):
        dt = ns * 1e-9
        duration = PITCH / OMEGA
        i = np.zeros(4)
        psi = np.zeros(4)
        peak = np.zeros(3)
        minimum = np.inf
        returned = 0.0
        for n in range(int(np.ceil(duration / dt))):
            if n % 1000 == 0:
                guard()
            end = min(duration, (n + 1) * dt)
            h = end - n * dt
            target = psi + h * (-297 - 0.5 * R * i)
            trial = i.copy()
            for _ in range(16):
                _, p, L, tau = self.model.state(end * OMEGA, trial)
                residual = target - p - 0.5 * h * R * trial
                blocked = (trial == 0) & (residual <= 0)
                residual[blocked] = 0
                if abs(residual).max() < 1e-14:
                    break
                mat = L + 0.5 * h * R * np.eye(4)
                mat[blocked] = np.eye(4)[blocked]
                trial = np.maximum(trial + np.linalg.solve(mat, residual), 0)
            else:
                raise ValueError("off-path inversion failed")
            returned += 295 * h * (i + trial).sum() / 2
            i, psi = trial, p
            peak = np.maximum(peak, [abs(psi).max(), abs(tau), abs(i).max()])
            minimum = min(minimum, np.linalg.eigvalsh(L)[0] * 1e6)
        vals = {
            "off_flux_wb_turn": peak[0],
            "off_nm": peak[1],
            "off_current_a": peak[2],
            "off_return_j": returned,
            "min_eigen_uh": minimum,
        }
        for k, v in vals.items():
            self.metric(k, v, f"off {ns} ns", lower=k == "min_eigen_uh")
        return {"step_ns": ns, "steps": n + 1, "pitch_s": duration, **vals}

    def verdict(self):
        if self.misses:
            return "miss"
        if self.unknown or not set(self.limits).issubset(self.worst):
            return "unresolved"
        return "pass"
