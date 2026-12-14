"""Why the coupled re-run finds no stroke: a diagnostic of one point of `examples/coupling_check.py`.

At the torque share that the coupling check asked (`--share`, from its JSON), the drive model's stroke is rebuilt and
the two field solves the check made are read back from the cache (no new solve when they are there): every phase at
once at the drive model's currents, and phase A alone at its current. From them:

1. flux: the map's own flux against phase A alone in FE, and the flux that phase A alone links into the other phases
   (the plain mutual flux, no cross-saturation);
2. mutual flux per phase as `coupled_on_map` takes it (all-phase FE minus the map's own flux) and with the FE's own
   flux instead of the map's, each over phase A's peak flux;
3. torque from the energy balance, sum over the phases of the loop of i dpsi over one rotor pole pitch, against the
   Arkkio torque, for the all-phase and the alone solve;
4. the phase voltage the all-phase fluxes need at these currents (omega dpsi/dtheta + R i) against the bus voltage;
5. per phase, why `fixed_stroke` with the mutual flux as offset is not valid: the single-pulse check, the periodic
   bracket (G at zero and at the cap) and the current-limit flag.

Run from the repo root (same cache as the coupling check):
  python examples/coupling_diag.py SETUP --point top --share 0.98 [--cache-dir DIR] [--workers N] [--json PATH]
"""
import argparse
import importlib.util
import json
import math
from pathlib import Path

import numpy as np

from srmapp.case import evaluate_design, map_request
from srmapp.drive import envelope as env
from srmapp.drive.coupled import fe_solve, map_values, uncoupled_on_map, winding_map
from srmcore.maps import build_map
from srmcore.maps.stroke import DEFAULT_STROKE_ANGLES, stroke_angles
from srmcore.mesh import build_machine_mesh

_spec = importlib.util.spec_from_file_location("coupling_check", Path(__file__).with_name("coupling_check.py"))
cc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cc)


def shifted(values: np.ndarray, angles: np.ndarray, shift: float, tau: float) -> np.ndarray:
    """values(theta - shift) of a trace sampled at `angles`, periodic over tau."""
    return np.interp(angles - shift, angles, values, period=tau)


def loop_work(i: np.ndarray, psi: np.ndarray) -> float:
    """The loop integral of i dpsi over one period of samples (closed: the last sample joins the first)."""
    i_next, psi_next = np.roll(i, -1), np.roll(psi, -1)
    return float(np.sum(0.5 * (i + i_next) * (psi_next - psi)))


def phase_voltage(psi: np.ndarray, i: np.ndarray, angles: np.ndarray, tau: float, omega: float, r: float):
    """omega dpsi/dtheta + R i between samples (periodic)."""
    d_th = np.diff(np.append(angles, angles[0] + tau))
    return omega * (np.roll(psi, -1) - psi) / d_th + r * 0.5 * (i + np.roll(i, -1))


def why_invalid(capped, machine, volts, r, rpm, first, offset, n_theta=env.N_THETA):
    """The pieces of `fixed_stroke`'s validity for one phase with `offset` (phase A's frame, table angles)."""
    period = 2 * math.pi / machine.n_rotor_poles
    n = n_theta - 1
    on, off = round(first.theta_on / period * n), round(first.theta_off / period * n)
    t = env._tables(capped, period, first.current_limit, n_theta)
    omega = rpm * 2 * math.pi / 60
    o, f = np.array([on]), np.array([off])
    _, _, _, pulse_ok = env._simulate(t, omega, volts, r, o, f, offset=offset)
    cap = float(t.psi[on % n, -1])
    out = {"single_pulse_valid": bool(pulse_ok[0]), "cap_flux": cap}
    for name, p0 in (("zero", 0.0), ("cap", cap)):
        _, _, _, end, peak, beyond = env._run(t, omega, volts, r, o, f, np.array([p0]), offset=offset)
        out[f"g_{name}"] = float(end[0] - p0)
        out[f"peak_{name}"] = float(peak[0])
        out[f"beyond_{name}"] = bool(beyond[0])
    trace = env.fixed_stroke(capped, machine, volts, r, rpm, first.theta_on, first.theta_off, first.current_limit,
                             n_theta=n_theta, flux_offset=offset)
    out["valid"] = bool(trace.valid)
    d_off = np.diff(offset)
    out["max_offset_drop_per_step"] = float(-d_off.min())
    out["bus_flux_per_step"] = float(volts / omega * (t.theta[1] - t.theta[0]))
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("setup", type=Path)
    ap.add_argument("--point", choices=("base", "top"), required=True)
    ap.add_argument("--share", type=float, required=True, help="share of the required torque the check asked")
    ap.add_argument("--cache-dir", type=Path, default=Path("cache"))
    ap.add_argument("--workers", type=int, default=None)
    ap.add_argument("--json", type=Path)
    args = ap.parse_args()

    inputs = cc.read_setup(args.setup)
    req = inputs.requirements
    e = evaluate_design(inputs, thermal=False, workers=args.workers, cache_dir=args.cache_dir)
    if e.status != "ok" or e.winding is None:
        raise SystemExit(f"evaluation failed: {e.status} {e.error}")
    w = e.winding
    ref, i_map, _ = map_request(inputs)
    raw = build_map(ref, i_map, workers=args.workers, cache_dir=args.cache_dir)
    static = build_machine_mesh(ref)
    m = ref.machine
    q, tau = m.n_phases, 2 * math.pi / m.n_rotor_poles
    if args.point == "base":
        rpm, need = req.base_speed_rpm, req.peak_torque_nm
    else:
        rpm, need = req.max_speed_rpm, req.peak_power_w / (req.max_speed_rpm * 2 * math.pi / 60)
    k = round((1.0 - args.share) / cc.ASK_STEP)
    share = 1.0 - k * cc.ASK_STEP                   # the float the coupling check used, so its solves are cache hits
    required = need * share
    volts, r = req.bus_voltage_v, w.resistance
    omega = rpm * 2 * math.pi / 60

    angles = stroke_angles(static, tau, DEFAULT_STROKE_ANGLES)
    result = winding_map(raw, ref, w, m)
    base = uncoupled_on_map(result, m, volts, r, w.current, rpm, required, angles)
    if base is None:
        raise SystemExit("no stroke at this share")
    first, t = base.first, base.tables
    angles = base.angles
    cur = base.currents
    solve = fe_solve(static, ref, w, m, workers=args.workers, cache_dir=args.cache_dir, with_l_inc=False)
    every = solve(angles, cur, None)
    alone_cur = np.zeros_like(cur)
    alone_cur[:, 0] = cur[:, 0]
    alone = solve(angles, alone_cur, None)

    own_map, _ = map_values(t, angles, cur)
    own_fe = np.stack([shifted(alone.psi[:, 0], angles, j * tau / q, tau) for j in range(q)], axis=1)
    peak = float(np.abs(own_map[:, 0]).max())
    mutual_map = every.psi - own_map
    mutual_fe = every.psi - own_fe
    offsets = [np.interp(t.theta + j * tau / q, angles, mutual_map[:, j], period=tau) for j in range(q)]
    capped = env.capped_map(result, w.current)

    rep = {
        "point": args.point, "rpm": rpm, "share": share, "required_nm": required, "bus_v": volts,
        "theta_on": first.theta_on, "theta_off": first.theta_off, "current_limit_a": first.current_limit,
        "psi_continuous_start": first.psi_on,
        "peak_flux_a": peak,
        "flux_map_vs_fe_alone": float(np.abs(own_map[:, 0] - alone.psi[:, 0]).max()) / peak,
        "alone_links_into_phase": [float(np.abs(alone.psi[:, j]).max()) / peak for j in range(q)],
        "mutual_map_max": [float(np.abs(mutual_map[:, j]).max()) / peak for j in range(q)],
        "mutual_fe_max": [float(np.abs(mutual_fe[:, j]).max()) / peak for j in range(q)],
        "arkkio_all_nm": float(np.mean(every.torque)),
        "arkkio_alone_summed_nm": float(np.mean(sum(shifted(alone.torque, angles, j * tau / q, tau)
                                                    for j in range(q)))),
        "loop_all_nm": sum(loop_work(cur[:, j], every.psi[:, j]) for j in range(q)) / tau,
        "loop_alone_nm": q * loop_work(cur[:, 0], alone.psi[:, 0]) / tau,
        "loop_map_nm": sum(loop_work(cur[:, j], own_map[:, j]) for j in range(q)) / tau,
        "voltage_all_max_v": [float(np.abs(phase_voltage(every.psi[:, j], cur[:, j], angles, tau, omega, r)).max())
                              for j in range(q)],
        "voltage_alone_max_v": float(np.abs(phase_voltage(alone.psi[:, 0], cur[:, 0], angles, tau, omega, r)).max()),
        "phases": [why_invalid(capped, m, volts, r, rpm, first, offsets[j]) for j in range(q)],
        "arrays": {"angles": angles.tolist(), "currents": cur.tolist(), "psi_all": every.psi.tolist(),
                   "psi_alone": alone.psi.tolist(), "torque_all": every.torque.tolist(),
                   "torque_alone": alone.torque.tolist(), "own_map": own_map.tolist()},
    }
    for k, v in rep.items():
        if k != "arrays":
            print(f"{k}: {v}")
    if args.json:
        args.json.write_text(json.dumps(rep, indent=1) + "\n")


if __name__ == "__main__":
    main()
