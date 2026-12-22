"""Joint drive model: every phase's voltage equation solved together, on the map's own flux plus a linearised
difference.

The phase-A tables `t` of the drive envelope (`envelope._tables`: n_theta rows over one rotor pole pitch τ, rotor
angle θ, phase A aligned at 0, current axis 0 to the current limit) give each phase's own flux: phase j at grid row
k reads row k - s_j, s_j = round(j·n/q), n = n_theta - 1, as `envelope._run` reads phase A. An all-phase state
known at the stroke angles (the phase currents I (n_t, q), the all-phase flux ψ and the incremental inductance
matrix L = ∂ψ/∂i (n_t, q, q)) adds what the map lacks. The flux of the phases is

    ψ_j(θ, i) = w_j(θ) ψ_map,j(θ, i_j) + G_j(θ) + Σ_m M_jm(θ)(i_m - I_m(θ)),

with G = ψ - w ψ_map(I) and M = L - diag(w L_map(I)) (L_map the map's own incremental inductance at I, `map_l_inc`),
so the model equals the all-phase flux and its incremental inductance at I. Only w, G, M and I are linear between
the stroke angles (periodic); the own flux is read on the table rows. w_j = min(1, L_jj / L_map,jj(I_j)) is the
share of the map's own curvature the phase keeps: 1 where the all-phase self inductance is at least the map's (with
no coupling w = 1, G = 0 and M = 0, and every phase runs the drive envelope's own stroke on the same table,
`envelope.fixed_stroke`), below 1 where the other phases saturate the phase's path, so the model's own incremental
inductance w L_map(i_j) + M_jj stays at or above 0 at every current (the map's own curvature, taken whole, would
drive it negative there). All q phases run at once on the table grid (n steps per pitch). Phase j fires at phase
A's turn-on and turn-off shifted by s_j rows, snapped to the grid as `envelope.fixed_stroke` snaps them.

Each phase is in one of three converter modes during a step, as in `envelope._run`:
- voltage: the phase flux follows dψ_j = (v_j - R i_j)/ω dθ (explicit in i_j), v_j = +V while the pulse is on and
  -V after turn-off;
- limit: during the pulse the current is held at the current limit (ideal chopping);
- zero: the current is held at 0 (the switches and diodes carry no negative current).
A step solves the voltage-mode currents from their fluxes with the other phases at their fixed currents (Newton on
the phases' own flux u_j = ψ_map,j(i_j), the table slope and M in the Jacobian; with M = 0 the own flux is
(ψ - G)/w, no iteration), then moves phases between modes: voltage to limit when the own flux passes the table's
flux at the limit in the pulse, voltage to zero when it falls below 0, limit to voltage when holding the limit needs
more than +V, zero to voltage when the applied voltage would drive the current above 0. A phase that changed mode
once in a step keeps its new mode for the rest of that step. `beyond` is set, as in `_run`, when holding the limit
needs less than -V or a phase after turn-off has an own flux above the limit's: the current would rise above the
limit whatever the converter does (the current read from the table stops at the limit).

The periodic steady state is the start flux x (one value per phase at θ = 0) whose period ends where it started.
Each period is simulated from x; Newton steps on F(x) - x (F the end flux of a period, its Jacobian by finite
differences, then Broyden updates while each step at least halves the change) move x; a step that does not is
followed by one plain step x ← F(x) and a fresh Jacobian. It has converged when the flux of every phase changes by
less than `PERIODIC_TOL` of the table's largest flux over one period, within `MAX_PERIODS` simulated periods. As in
the envelope, a stroke is valid when it converged and either no step was `beyond` or every phase is a single pulse:
its own flux at its turn-on is at most 1 % of its peak own flux (the envelope's single-pulse rule, which ignores
`beyond`)."""
import math
from dataclasses import dataclass

import numpy as np

VOLTAGE, LIMIT, ZERO = 0, 1, 2
PERIODIC_TOL = 1e-6          # flux change over one period at the periodic state, fraction of the table's largest flux
MAX_PERIODS = 200            # periods simulated in the periodic search, finite-difference periods included
SINGLE_PULSE_SHARE = 0.01    # own flux at turn-on, fraction of the phase's peak own flux, of a single pulse
_FD_STEP = 1e-5              # finite-difference flux step of the Newton Jacobian, fraction of the table's largest flux
_NEWTON_TOL = 1e-12          # flux residual of a step's current solve, fraction of the table's largest flux
_NEWTON_MAX = 30
_W_MIN = 1e-3                # smallest share of the map's own curvature, so the own flux stays a usable unknown
_EPS = 1e-9


def map_values(t, angles: np.ndarray, currents: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The map's own (uncoupled) flux of every phase (n_t, q) and the sum of the phase torques (n_t,) at the rotor
    `angles` with the phase currents `currents` (n_t, q): phase j at angle θ reads phase A's table at θ - j·τ/q.
    `t` is the envelope's table of the stroke (`envelope._tables`); between table rows the values are linear in θ."""
    tau = float(t.theta[-1])
    n = t.theta.size - 1
    q = currents.shape[1]
    psi = np.empty_like(currents, dtype=float)
    torque = np.zeros(len(angles))
    for j in range(q):
        x = ((np.asarray(angles) - j * tau / q) % tau) / tau * n
        k = np.minimum(np.floor(x).astype(int), n - 1)
        f = x - k
        for out, table in ((psi, t.psi), (None, t.torque)):
            lo = np.array([np.interp(c, t.current, table[kk]) for c, kk in zip(currents[:, j], k)])
            hi = np.array([np.interp(c, t.current, table[kk + 1]) for c, kk in zip(currents[:, j], k)])
            value = (1 - f) * lo + f * hi
            if out is None:
                torque += value
            else:
                out[:, j] = value
    return psi, torque


def map_l_inc(t, angles: np.ndarray, currents: np.ndarray) -> np.ndarray:
    """The map's own incremental inductance as a diagonal matrix (n_t, q, q), H: phase j's ∂ψ/∂i read from phase
    A's table at θ - j·τ/q (`map_values`), the secant over half a current step of the table on each side (one-sided
    at 0 and at the table's top). No mutual terms."""
    top, h = float(t.current[-1]), 0.5 * float(t.current[1] - t.current[0])
    lo, hi = np.maximum(currents - h, 0.0), np.minimum(currents + h, top)
    psi_lo, _ = map_values(t, angles, lo)
    psi_hi, _ = map_values(t, angles, hi)
    diag = (psi_hi - psi_lo) / (hi - lo)
    out = np.zeros(currents.shape + (currents.shape[1],))
    idx = np.arange(currents.shape[1])
    out[:, idx, idx] = diag
    return out


def corrections(t, angles: np.ndarray, psi: np.ndarray, current: np.ndarray,
                l_inc: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """The terms (w (n_t, q), G (n_t, q), M (n_t, q, q)) of the joint model (see the module) built on the all-phase
    state (`current`, `psi`, `l_inc`) at the stroke `angles`."""
    base, _ = map_values(t, angles, current)
    own_l = np.diagonal(map_l_inc(t, angles, current), axis1=1, axis2=2)
    self_l = np.diagonal(l_inc, axis1=1, axis2=2)
    with np.errstate(divide="ignore", invalid="ignore"):
        w = np.where(own_l > 0, np.clip(self_l / own_l, _W_MIN, 1.0), 1.0)
    g = psi - w * base
    m = np.array(l_inc, dtype=float, copy=True)
    idx = np.arange(current.shape[1])
    m[:, idx, idx] -= w * own_l
    return w, g, m


def model_flux(t, angles: np.ndarray, psi: np.ndarray, current: np.ndarray, l_inc: np.ndarray,
               at: np.ndarray) -> np.ndarray:
    """The flux (n_t, q) the joint model built on the state (`current`, `psi`, `l_inc`) gives at the phase currents
    `at` (n_t, q), all at the stroke `angles`: w ψ_map(at) + G + M·(at - current)."""
    w, g, m = corrections(t, angles, psi, current, l_inc)
    own, _ = map_values(t, angles, at)
    return w * own + g + np.einsum("tjl,tl->tj", m, at - current)


@dataclass(frozen=True, eq=False)
class JointTrace:
    """One periodic stroke of all phases on the table grid `theta` (n,) = k·τ/n, rotor angle. `psi` and `current`
    (n, q) are the state at each grid angle (total flux in Wb-turns, A), `mode` (n, q) the converter mode of the step
    that starts there (`VOLTAGE`, `LIMIT`, `ZERO`). `valid` is true when the periodic state converged and either no
    step was `beyond` the current limit or every phase is a single pulse (see the module). `periods` counts the
    simulated periods. `torque_loop` is Σ_j ∮ i_j dψ_j / τ, the mean torque (N·m) the energy balance of the flux
    model gives for the stroke. `end_psi` is the actual terminal flux after the last integration step. It may
    differ from the first sample within the periodic convergence tolerance."""
    theta: np.ndarray
    psi: np.ndarray
    current: np.ndarray
    mode: np.ndarray
    period: float
    valid: bool
    converged: bool
    beyond: bool
    periods: int
    end_psi: np.ndarray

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
    """The flux model and the converter on the table grid; `run_period(x)` runs one period from the start flux x.
    The state of a phase is its total flux, its own flux (the map's flux at its current) and its current."""

    def __init__(self, t, angles, w, g, m, current, omega, volts, resistance, on, off):
        n = t.theta.size - 1
        q = g.shape[1]
        period = float(t.theta[-1])
        theta = np.arange(n) * period / n
        self.n, self.q, self.dth, self.period = n, q, t.theta[1] - t.theta[0], period
        self.tpsi, self.tcur = t.psi, t.current
        self.limit = float(t.current[-1])
        self.w = _periodic_interp(theta, angles, w, period)
        self.g = _periodic_interp(theta, angles, g, period)
        self.m = _periodic_interp(theta, angles, m, period)
        self.I = _periodic_interp(theta, angles, current, period)
        self.coupled = bool(np.any(self.m != 0.0))
        self.omega, self.volts, self.r = omega, volts, resistance
        self.shift = np.rint(np.arange(q) * n / q).astype(int)
        width = off - on
        rows = np.arange(n)[:, None]
        self.on = on
        self.pulse = ((rows - self.shift[None, :] - on) % n < width) if width < n else np.ones((n, q), bool)
        self.peak = max(float(t.psi[:, -1].max()), 1e-12)
        self.newton_tol = _NEWTON_TOL * self.peak

    def rows(self, a: int, end: bool) -> np.ndarray:
        """Table rows of every phase at grid index `a` (start of a step) or at the end of the step from `a`: rows
        1..n at the end, as `envelope._run` reads them."""
        r = (a - self.shift) % self.n
        return r + 1 if end else r

    def own_current(self, rows, u, which):
        """Current and its slope ∂i/∂u of the phases `which` (indices) from their own flux u on their table rows."""
        cur, slope = np.zeros(len(which)), np.zeros(len(which))
        for c, j in enumerate(which):
            row = self.tpsi[rows[j]]
            if u[c] > 0:
                cur[c] = np.interp(u[c], row, self.tcur)
            k = min(max(int(np.searchsorted(row, u[c], side="right")) - 1, 0), row.size - 2)
            d = row[k + 1] - row[k]
            if u[c] <= row[-1] and d > 0:
                slope[c] = (self.tcur[k + 1] - self.tcur[k]) / d
        return cur, slope

    def solve(self, k, rows, psi_v, mode, guess):
        """State at grid index k (table rows `rows`): voltage-mode phases take the total flux `psi_v`, the others
        their fixed current. `guess` is a current to start the voltage-mode solve from. Returns (total flux, own
        flux, current)."""
        W, G, M, I = self.w[k % self.n], self.g[k % self.n], self.m[k % self.n], self.I[k % self.n]
        top = self.tpsi[rows, -1]
        cur = np.where(mode == LIMIT, self.limit, 0.0)
        own = np.where(mode == LIMIT, top, 0.0)
        v = np.flatnonzero(mode == VOLTAGE)
        if v.size:
            trial = np.where(mode == VOLTAGE, guess, cur)
            u = (psi_v[v] - G[v] - M[v] @ (trial - I)) / W[v]
            i_v, s_v = self.own_current(rows, u, v)
            cur[v] = i_v
            if self.coupled:
                res = W[v] * u + G[v] + M[v] @ (cur - I) - psi_v[v]
                for _ in range(_NEWTON_MAX):
                    if np.abs(res).max() <= self.newton_tol:
                        break
                    jac = np.diag(W[v]) + M[np.ix_(v, v)] * s_v[None, :]
                    try:
                        du = np.linalg.solve(jac, res)
                    except np.linalg.LinAlgError:
                        du = res / W[v]
                    for _ in range(20):          # halve the step until the residual falls
                        u_new = u - du
                        i_new, s_new = self.own_current(rows, u_new, v)
                        c_new = cur.copy()
                        c_new[v] = i_new
                        r_new = W[v] * u_new + G[v] + M[v] @ (c_new - I) - psi_v[v]
                        if np.abs(r_new).max() < np.abs(res).max():
                            break
                        du = 0.5 * du
                    u, s_v, cur, res = u_new, s_new, c_new, r_new
            own[v] = u
        psi = W * own + G + M @ (cur - I)
        psi[v] = psi_v[v]
        return psi, own, cur

    def start_state(self, x):
        """A consistent state at index 0 from the start flux x: phases whose own flux would be below 0 are held at
        0, phases in the pulse above the limit's flux at the limit."""
        rows = self.rows(0, end=False)
        top = self.tpsi[rows, -1]
        mode = np.full(self.q, VOLTAGE)
        guess = self.I[0]
        psi, own, cur = self.solve(0, rows, x, mode, guess)
        for _ in range(self.q + 1):
            new = mode.copy()
            new[(mode == VOLTAGE) & (own < 0)] = ZERO
            new[(mode == VOLTAGE) & self.pulse[0] & (own > top)] = LIMIT
            if np.array_equal(new, mode):
                break
            mode = new
            psi, own, cur = self.solve(0, rows, x, mode, cur)
        return psi, own, cur, mode

    def step(self, a, psi, cur, mode):
        """One step from grid index a (total flux psi, current cur, mode at a) to a + 1. Returns (psi, own, cur,
        mode, beyond)."""
        pulse = self.pulse[a]
        rows = self.rows(a, end=True)
        top = self.tpsi[rows, -1]
        vapp = np.where(pulse, self.volts, -self.volts)
        mode = np.where((mode == LIMIT) & ~pulse, VOLTAGE, mode)
        target = psi + (vapp - self.r * cur) / self.omega * self.dth
        locked = np.zeros(self.q, bool)
        for _ in range(self.q + 1):
            new_psi, new_own, new_cur = self.solve(a + 1, rows, target, mode, cur)
            v_need = self.omega * (new_psi - psi) / self.dth + self.r * cur
            new = mode.copy()
            volt = mode == VOLTAGE
            new[volt & pulse & (new_own > top)] = LIMIT
            new[volt & (new_own < 0)] = ZERO
            new[(mode == LIMIT) & (v_need > self.volts + _EPS * self.volts)] = VOLTAGE
            new[(mode == ZERO) & (vapp > v_need + _EPS * self.volts)] = VOLTAGE
            new = np.where(locked, mode, new)
            if np.array_equal(new, mode):
                break
            locked |= new != mode
            mode = new
        beyond = bool(np.any((mode == LIMIT) & (v_need < -self.volts - _EPS * self.volts))
                      or np.any((mode == VOLTAGE) & ~pulse & (new_own > top * (1 + _EPS))))
        return new_psi, new_own, new_cur, mode, beyond

    def run_period(self, x, record=False):
        psi, own, cur, mode = self.start_state(x)
        beyond = False
        if record:
            shape = (self.n, self.q)
            ps, us, cs, ms = np.empty(shape), np.empty(shape), np.empty(shape), np.empty(shape, np.int8)
        for a in range(self.n):
            if record:
                ps[a], us[a], cs[a] = psi, own, cur
            psi, own, cur, mode, b = self.step(a, psi, cur, mode)
            if record:
                ms[a] = mode
            beyond |= b
        return (psi, beyond, ps, us, cs, ms) if record else (psi, beyond)

    def single_pulse(self, own: np.ndarray) -> bool:
        """True when every phase's own flux at its turn-on is at most `SINGLE_PULSE_SHARE` of its peak own flux."""
        at_on = own[(self.on + self.shift) % self.n, np.arange(self.q)]
        peak = np.abs(own).max(axis=0)
        return bool(np.all(at_on <= SINGLE_PULSE_SHARE * peak))


def joint_stroke(t, angles: np.ndarray, psi: np.ndarray, current: np.ndarray, l_inc: np.ndarray, *, rpm: float,
                 bus_voltage: float, resistance: float, theta_on: float, theta_off: float,
                 max_periods: int = MAX_PERIODS, strength: float = 1.0) -> JointTrace:
    """The periodic stroke of all phases on phase A's tables `t` (`envelope._tables`; the current limit is the
    table's top current) corrected by the all-phase state (`current`, `psi`, `l_inc`) given at the rotor `angles`
    (n_t,) over one rotor pole pitch: `psi` and `current` are (n_t, q) in Wb-turns and A, `l_inc` (n_t, q, q) in H.
    Phase A fires from `theta_on` to `theta_off` (rad on phase A's table, 0 = aligned; `theta_off` may exceed one
    pitch), phase j the same shifted by j·τ/q, at bus voltage `bus_voltage` (V), phase resistance `resistance` (Ω)
    and `rpm`. `strength` s in [0, 1] scales the corrections to w = 1 + s(w - 1), s·G and s·M: 0 runs every phase on
    the map alone at its own flux, 1 is the joint model (see `drive.coupled` for its use)."""
    if not 0.0 <= strength <= 1.0:
        raise ValueError(f"strength must be in [0, 1], got {strength}")
    angles = np.asarray(angles, dtype=float)
    psi, current, l_inc = (np.asarray(a, dtype=float) for a in (psi, current, l_inc))
    n_t, q = psi.shape
    if current.shape != (n_t, q) or l_inc.shape != (n_t, q, q) or angles.shape != (n_t,):
        raise ValueError(f"angles (n_t,), psi and current (n_t, q) and l_inc (n_t, q, q) must agree, got "
                         f"{angles.shape}, {psi.shape}, {current.shape}, {l_inc.shape}")
    if not float(t.current[-1]) > 0:
        raise ValueError(f"the table's current limit {t.current[-1]} A must be positive")
    period = float(t.theta[-1])
    n = t.theta.size - 1
    on, off = round(theta_on / period * n), round(theta_off / period * n)
    if not 0 <= on < off:
        raise ValueError(f"the pulse needs 0 <= theta_on < theta_off, got {theta_on} and {theta_off} rad")
    omega = rpm * 2 * math.pi / 60
    w, g, mm = corrections(t, angles, psi, current, l_inc)
    if strength != 1.0:
        w, g, mm = 1.0 + strength * (w - 1.0), strength * g, strength * mm
    m = _Model(t, angles, w, g, mm, current, omega, bus_voltage, resistance, on, off)
    tol = PERIODIC_TOL * m.peak
    h = _FD_STEP * m.peak
    rows0 = m.rows(0, end=False)
    own0 = np.array([np.interp(m.I[0, j], t.current, t.psi[rows0[j]]) for j in range(q)])
    x = m.w[0] * own0 + m.g[0]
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
    end, beyond, ps, us, cs, ms = m.run_period(x, record=True)
    count += 1
    theta = np.arange(n) * period / n
    valid = converged and (not beyond or m.single_pulse(us))
    return JointTrace(theta, ps, cs, ms, period, valid, converged, beyond, count, end)
