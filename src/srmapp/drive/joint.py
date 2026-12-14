"""Joint drive model: every phase's voltage equation solved together on a linearised all-phase flux model.

The flux of the phases is ψ(θ, i) ≈ ψ_k(θ) + L_k(θ)(i - I_k(θ)) around a known state: the phase currents I_k (n_t, q)
at the stroke angles, the all-phase flux ψ_k there and the incremental inductance matrix L_k = ∂ψ/∂i (n_t, q, q),
each linear between the stroke angles and periodic over one rotor pole pitch τ. All q phases run at once on the
table grid of the drive envelope (n_theta - 1 steps per pitch, rotor angle θ, phase A aligned at 0). Phase j fires
at phase A's turn-on and turn-off shifted by j·τ/q, snapped to the grid as `envelope.fixed_stroke` snaps them.

Each phase is in one of three converter modes during a step, as in `envelope._run`:
- voltage: the phase flux follows dψ_j = (v_j - R i_j)/ω dθ (explicit in i_j), v_j = +V while the pulse is on and
  -V after turn-off;
- limit: during the pulse the current is held at the current limit (ideal chopping);
- zero: the current is held at 0 (the switches and diodes carry no negative current).
A step solves the mixed linear system (the currents of the voltage-mode phases from their fluxes, the fluxes of the
others from their fixed currents) and then moves phases between modes: voltage to limit when the current passes the
limit in the pulse, voltage to zero when it falls below 0, limit to voltage when holding the limit needs more than
+V, zero to voltage when the applied voltage would drive the current above 0. A phase that changed mode once in a
step keeps its new mode for the rest of that step. `beyond` is set, as in `_run`, when holding the limit needs less
than -V or a phase after turn-off carries more than the limit: the current would rise above the limit whatever the
converter does.

The periodic steady state is the start flux x (one value per phase at θ = 0) whose period ends where it started.
Each period is simulated from x; Newton steps on F(x) - x (F the end flux of a period, its Jacobian by finite
differences, then Broyden updates while each step at least halves the change) move x; a step that does not is
followed by one plain step x ← F(x) and a fresh Jacobian. It has converged
when the flux of every phase changes by less than `PERIODIC_TOL` of the peak flux over one period, within
`MAX_PERIODS` simulated periods; else the trace is not valid."""
import math
from dataclasses import dataclass

import numpy as np

from .envelope import N_THETA

VOLTAGE, LIMIT, ZERO = 0, 1, 2
PERIODIC_TOL = 1e-6          # flux change over one period at the periodic state, fraction of the peak flux
MAX_PERIODS = 50             # periods simulated in the periodic search, finite-difference periods included
_FD_STEP = 1e-5              # finite-difference flux step of the Newton Jacobian, fraction of the peak flux
_EPS = 1e-9


@dataclass(frozen=True, eq=False)
class JointTrace:
    """One periodic stroke of all phases on the table grid `theta` (n,) = k·τ/n, rotor angle. `psi` and `current`
    (n, q) are the state at each grid angle (Wb-turns, A), `mode` (n, q) the converter mode of the step that starts
    there (`VOLTAGE`, `LIMIT`, `ZERO`). `valid` is true when the periodic state converged and no step was `beyond`
    the current limit. `periods` counts the simulated periods. `torque_loop` is Σ_j ∮ i_j dψ_j / τ, the mean torque
    (N·m) the energy balance of the flux model gives for the stroke."""
    theta: np.ndarray
    psi: np.ndarray
    current: np.ndarray
    mode: np.ndarray
    period: float
    valid: bool
    converged: bool
    beyond: bool
    periods: int

    def currents_at(self, angles: np.ndarray) -> np.ndarray:
        """Phase currents (len(angles), q) at the rotor `angles`, linear between grid angles, periodic."""
        angles = np.asarray(angles, dtype=float)
        return np.stack([np.interp(angles, self.theta, self.current[:, j], period=self.period)
                         for j in range(self.current.shape[1])], axis=1)

    @property
    def torque_loop(self) -> float:
        psi = np.vstack([self.psi, self.psi[:1]])
        cur = np.vstack([self.current, self.current[:1]])
        return float(np.sum(0.5 * (cur[1:] + cur[:-1]) * np.diff(psi, axis=0)) / self.period)


def _periodic_interp(theta: np.ndarray, angles: np.ndarray, values: np.ndarray, period: float) -> np.ndarray:
    flat = values.reshape(len(angles), -1)
    out = np.stack([np.interp(theta, angles, flat[:, c], period=period) for c in range(flat.shape[1])], axis=1)
    return out.reshape((len(theta),) + values.shape[1:])


class _Model:
    """The linearised flux model and the converter on the table grid; `period(x)` runs one period from the start flux
    x."""

    def __init__(self, angles, psi, current, l_inc, period, omega, volts, resistance, current_limit, on, off,
                 n_theta):
        n = n_theta - 1
        q = psi.shape[1]
        theta = np.arange(n + 1) * period / n
        self.n, self.q, self.dth, self.period = n, q, period / n, period
        self.L = _periodic_interp(theta, angles, l_inc, period)
        self.I = _periodic_interp(theta, angles, current, period)
        g = psi - np.einsum("tjl,tl->tj", l_inc, current)
        self.P = _periodic_interp(theta, angles, g, period) + np.einsum("tjl,tl->tj", self.L, self.I)
        self.omega, self.volts, self.r, self.limit = omega, volts, resistance, current_limit
        shift = np.rint(np.arange(q) * n / q).astype(int)
        width = off - on
        rows = np.arange(n)[:, None]
        self.pulse = ((rows - shift[None, :] - on) % n < width) if width < n else np.ones((n, q), bool)
        self.peak = max(float(np.abs(psi).max()), 1e-12)

    def solve(self, k, psi_v, mode):
        """State at grid index k: voltage-mode phases take the flux `psi_v`, the others their fixed current.
        Returns (flux, current)."""
        P, I, L = self.P[k], self.I[k], self.L[k]
        fixed = mode != VOLTAGE
        cur = np.where(mode == LIMIT, self.limit, 0.0)
        d = cur - I
        v = ~fixed
        if v.any():
            rhs = psi_v[v] - P[v] - L[np.ix_(v, fixed)] @ d[fixed]
            d[v] = np.linalg.solve(L[np.ix_(v, v)], rhs)
            cur = np.where(v, I + d, cur)
        psi = np.where(v, psi_v, P + L @ d)
        return psi, cur

    def start_state(self, x):
        """A consistent state at index 0 from the start flux x: phases whose current would be below 0 are held at
        0, phases in the pulse above the limit at the limit."""
        mode = np.full(self.q, VOLTAGE)
        psi, cur = self.solve(0, x, mode)
        for _ in range(self.q + 1):
            new = mode.copy()
            new[(mode == VOLTAGE) & (cur < 0)] = ZERO
            new[(mode == VOLTAGE) & self.pulse[0] & (cur > self.limit * (1 + _EPS))] = LIMIT
            if np.array_equal(new, mode):
                break
            mode = new
            psi, cur = self.solve(0, np.where(mode == VOLTAGE, x, 0.0), mode)
        return psi, cur, mode

    def step(self, a, psi, cur, mode):
        """One step from grid index a (state psi, cur, mode at a) to a + 1. Returns (psi, cur, mode, beyond)."""
        pulse = self.pulse[a]
        kb = (a + 1) % self.n
        vapp = np.where(pulse, self.volts, -self.volts)
        mode = np.where((mode == LIMIT) & ~pulse, VOLTAGE, mode)
        target = psi + (vapp - self.r * cur) / self.omega * self.dth
        locked = np.zeros(self.q, bool)
        beyond = False
        for _ in range(self.q + 1):
            new_psi, new_cur = self.solve(kb, target, mode)
            v_need = self.omega * (new_psi - psi) / self.dth + self.r * np.where(mode == LIMIT, self.limit, 0.0)
            new = mode.copy()
            volt = mode == VOLTAGE
            new[volt & pulse & (new_cur > self.limit * (1 + _EPS))] = LIMIT
            new[volt & (new_cur < 0)] = ZERO
            new[(mode == LIMIT) & (v_need > self.volts * (1 + _EPS))] = VOLTAGE
            new[(mode == ZERO) & (vapp > v_need * (1 + _EPS) + _EPS)] = VOLTAGE
            new = np.where(locked, mode, new)
            if np.array_equal(new, mode):
                break
            locked |= new != mode
            mode = new
        beyond = bool(np.any((mode == LIMIT) & (v_need < -self.volts * (1 + _EPS)))
                      or np.any((mode == VOLTAGE) & ~pulse & (new_cur > self.limit * (1 + 1e-6))))
        return new_psi, new_cur, mode, beyond

    def run_period(self, x, record=False):
        psi, cur, mode = self.start_state(x)
        beyond = False
        if record:
            ps, cs, ms = np.empty((self.n, self.q)), np.empty((self.n, self.q)), np.empty((self.n, self.q), np.int8)
        for a in range(self.n):
            if record:
                ps[a], cs[a] = psi, cur
            psi, cur, mode, b = self.step(a, psi, cur, mode)
            if record:
                ms[a] = mode
            beyond |= b
        return (psi, beyond, ps, cs, ms) if record else (psi, beyond)


def joint_stroke(angles: np.ndarray, psi: np.ndarray, current: np.ndarray, l_inc: np.ndarray, *, period: float,
                 rpm: float, bus_voltage: float, resistance: float, current_limit: float, theta_on: float,
                 theta_off: float, n_theta: int = N_THETA, max_periods: int = MAX_PERIODS) -> JointTrace:
    """The periodic stroke of all phases on the flux model linearised at the state (`current`, `psi`, `l_inc`) given
    at the rotor `angles` (n_t,) over one rotor pole pitch `period` (rad). `psi` and `current` are (n_t, q) in
    Wb-turns and A, `l_inc` (n_t, q, q) in H. Phase A fires from `theta_on` to `theta_off` (rad on phase A's table,
    0 = aligned; `theta_off` may exceed one pitch), phase j the same shifted by j·period/q, with the hysteresis limit
    `current_limit` (A), bus voltage `bus_voltage` (V), phase resistance `resistance` (Ω) at `rpm`."""
    angles = np.asarray(angles, dtype=float)
    psi, current, l_inc = (np.asarray(a, dtype=float) for a in (psi, current, l_inc))
    n_t, q = psi.shape
    if current.shape != (n_t, q) or l_inc.shape != (n_t, q, q) or angles.shape != (n_t,):
        raise ValueError(f"angles (n_t,), psi and current (n_t, q) and l_inc (n_t, q, q) must agree, got "
                         f"{angles.shape}, {psi.shape}, {current.shape}, {l_inc.shape}")
    if not current_limit > 0:
        raise ValueError(f"current limit {current_limit} A must be positive")
    n = n_theta - 1
    on, off = round(theta_on / period * n), round(theta_off / period * n)
    if not 0 <= on < off:
        raise ValueError(f"the pulse needs 0 <= theta_on < theta_off, got {theta_on} and {theta_off} rad")
    omega = rpm * 2 * math.pi / 60
    m = _Model(angles, psi, current, l_inc, period, omega, bus_voltage, resistance, current_limit, on, off, n_theta)
    tol = PERIODIC_TOL * m.peak
    h = _FD_STEP * m.peak
    x = m.P[0].copy()
    count = 0

    def F(y):
        nonlocal count
        count += 1
        return m.run_period(y)

    end, _ = F(x)
    g = end - x
    jac, plain = None, False
    while np.abs(g).max() > tol and count < max_periods:
        if jac is None and not plain and count + q + 1 <= max_periods:
            jac = np.empty((q, q))
            for j in range(q):
                e = x.copy()
                e[j] += h
                jac[:, j] = (F(e)[0] - e - g) / h
        newton = jac is not None
        if newton:
            try:
                y = x - np.linalg.solve(jac, g)
            except np.linalg.LinAlgError:
                y = x - np.linalg.lstsq(jac, g, rcond=None)[0]
        else:
            y = end                                   # the plain step x <- F(x)
        end_y, _ = F(y)
        g_y = end_y - y
        plain = False
        if newton and not np.abs(g_y).max() < 0.5 * np.abs(g).max():
            jac = None                                # poor progress: a plain step, then a fresh Jacobian
            plain = True
        if newton and jac is not None:                # Broyden's update along the step taken
            dx = y - x
            jac = jac + np.outer(g_y - g - jac @ dx, dx) / float(dx @ dx)
        if not newton or np.abs(g_y).max() < np.abs(g).max():
            x, end, g = y, end_y, g_y
    converged = bool(np.abs(g).max() <= tol)
    end, beyond, ps, cs, ms = m.run_period(x, record=True)
    count += 1
    theta = np.arange(n) * period / n
    return JointTrace(theta, ps, cs, ms, period, converged and not beyond, converged, beyond, count)
