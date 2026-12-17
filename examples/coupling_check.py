"""Coupled against uncoupled stroke of one setup file: how much the mutual flux between phases moves the torque, the
ripple and the current that the drive model (phase A alone, phases summed) reports.

The setup is evaluated as the web Evaluate does it, without the thermal rating (map at the reference turns, winding
choice). Then at two points, base speed with the required peak torque and top speed with the required peak power
(torque = P / omega), the least-copper stroke of the chosen winding is solved with every phase excited at once
(`srmapp.drive.coupled.coupled_stroke`, 60 stroke angles, up to --max-passes passes, 4 by default; each pass solves every phase at once and
runs the joint drive model of all phases on the map's own flux plus the all-phase difference linearised there). Torques are shaft torques: the stroke is asked for 1.12 x the required torque and the constant 0.12 x
required is taken off (builder's call B11). The stack is the evaluated one. When no stroke reaches that ask, the
torque asked is lowered in steps of `ASK_STEP` of the required torque, down to `ASK_FLOOR`, until one does (the 1.12
and 0.12 then apply to the lowered torque): the coupling is then measured within one step of the highest torque the
winding reaches, and `ask_share` (the share of the required torque asked) says so.

Columns: need = the required shaft torque; ask % = the share of it asked (100 unless lowered); drive, uncoupled,
first and coupled are at the torque asked; drive = the drive model's own torque; uncoupled = the map's torque at the
stroke angles, phases summed; first = coupled at the drive model's currents (no joint run); coupled = after the passes;
rel = coupled / uncoupled - 1; str = the coupling strength of the last pass's joint run (1 the full model; below 1
when the full model gave no valid stroke and the pass stepped part way); Irms u = the drive model's phase RMS current; Irms c = the largest coupled phase RMS
current; pass = all-phase solves; chg % = the largest phase RMS change the last pass's joint run makes; res % = the
flux residual of the last pass (its flux against the previous pass's model, over its peak flux; on the first pass against the map's own flux, reported but not a settling test). A second table gives each phase's coupled RMS current and the mutual-flux asymmetry (the largest difference
between a phase's mutual flux, moved to phase A's angle, and phase A's own, over phase A's peak flux).
With --uncoupled-fe, phase A alone is also solved and summed over the phases: uncoupled minus that is the map's
interpolation error, not coupling.

Run from the repo root:
  python examples/coupling_check.py SETUP.srm-setup.json [--cache-dir DIR] [--workers N] [--uncoupled-fe]
      [--json PATH]
"""
import argparse
import json
import math
import time
from pathlib import Path

import srmapp
import srmcore
from srmapp.case import CaseInputs, FixedWinding, evaluate_design, map_request
from srmapp.drive.coupled import MAX_PASSES, coupled_stroke
from srmapp.requirements import Requirements
from srmcore.maps import build_map
from srmcore.mesh import build_machine_mesh
from srmcore.model.design import Design, MeshSettings, RadialSRMParams, RegionMaterials

LIMIT_FIELDS = ("margin", "j_peak", "j_limit", "j_peak_max")
ASK_STEP = 0.01      # share of the required torque taken off per try when no stroke reaches the ask
ASK_FLOOR = 0.70     # lowest share of the required torque asked


def read_setup(path: Path) -> CaseInputs:
    """The case of a version-1 `srm-setup` file, as the web import reads it: `drive` overrides the bus voltage and
    the phase current, the `materials` section wins over any materials under `geometry.machine`, and the `search`
    section is not used."""
    doc = json.loads(Path(path).read_text())
    if doc.get("schema") != "srm-setup" or doc.get("version") != 1:
        raise ValueError(f"{path} is not a version-1 srm-setup file")
    missing = [s for s in ("requirements", "geometry", "materials", "winding") if doc.get(s) is None]
    if missing:
        raise ValueError(f"missing sections: {', '.join(missing)}")
    req = Requirements.model_validate(doc["requirements"])
    if (drive := doc.get("drive")) is not None:
        update = {"bus_voltage_v": drive["bus_voltage_v"]}
        if drive.get("phase_current_a") is not None:
            update["phase_current_a"] = drive["phase_current_a"]
        req = req.model_copy(update=update)
    geometry = doc["geometry"]
    machine = dict(geometry["machine"], materials=RegionMaterials.model_validate(doc["materials"]))
    w = doc["winding"]
    winding = FixedWinding.model_validate(w["fixed"]) if w["mode"] == "fixed" else "auto"
    return CaseInputs(requirements=req,
                      design=Design(machine=RadialSRMParams.model_validate(machine),
                                    mesh=MeshSettings(preset=geometry.get("preset", "full"))),
                      winding=winding, **{k: w.get(k) for k in LIMIT_FIELDS})


def asked_stroke(stroke, required_nm: float, step: float = ASK_STEP, floor: float = ASK_FLOOR):
    """`stroke(torque)` at the required torque, else at the highest share of it, in steps of `step` down to `floor`,
    that a stroke reaches. Returns (stroke or None, share asked). A try with no stroke runs no field solve."""
    n = round((1.0 - floor) / step)
    for k in range(n + 1):
        share = 1.0 - k * step
        c = stroke(required_nm * share)
        if c is not None:
            return c, share
    return None, floor


def _row(name, c, need_nm, share):
    if c is None:
        return {"point": name, "reached": False, "need_nm": need_nm, "ask_share": share}
    return {"point": name, "reached": True, "need_nm": need_nm, "ask_share": share, "rpm": c.rpm,
            "required_nm": c.required_nm, "em_nm": c.em_nm,
            "drive_nm": c.torque_drive_nm, "uncoupled_nm": c.torque_uncoupled_nm,
            "uncoupled_fe_nm": c.torque_uncoupled_fe_nm, "first_pass_nm": c.torque_first_pass_nm,
            "coupled_nm": c.torque_coupled_nm, "coupling_rel": c.coupling_rel,
            "ripple_uncoupled": c.ripple_uncoupled, "ripple_coupled": c.ripple_coupled,
            "i_rms_uncoupled_a": c.i_rms_uncoupled, "i_rms_a": c.i_rms, "i_peak_a": c.i_peak,
            "i_rms_phases_a": [float(x) for x in c.i_rms_phases],
            "passes": c.passes, "last_change": c.last_change, "flux_residual": c.flux_residual,
            "unsettled": c.unsettled, "strength": c.strength,
            "mutual_asymmetry": c.mutual_asymmetry, "theta_on": c.theta_on, "theta_off": c.theta_off,
            "current_limit_a": c.current_limit}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("setup", type=Path)
    ap.add_argument("--cache-dir", type=Path, default=Path("cache"))
    ap.add_argument("--workers", type=int, default=None)
    ap.add_argument("--uncoupled-fe", action="store_true", help="also solve phase A alone (60 more solves a point)")
    ap.add_argument("--max-passes", type=int, default=MAX_PASSES, help="all-phase solves a point (default 4)")
    ap.add_argument("--json", type=Path)
    args = ap.parse_args()

    inputs = read_setup(args.setup)
    req = inputs.requirements
    t0 = time.perf_counter()
    e = evaluate_design(inputs, thermal=False, workers=args.workers, cache_dir=args.cache_dir)
    if e.status != "ok" or e.winding is None:
        raise SystemExit(f"evaluation failed: {e.status} {e.error}")
    w = e.winding
    t_eval = time.perf_counter() - t0
    print(f"evaluated in {t_eval:.0f} s: {w.turns} turns, {w.paths} paths, {w.current:.1f} A limit, "
          f"R {w.resistance * 1e3:.2f} mOhm, feasible {e.feasible}")

    ref, i_map, _ = map_request(inputs)
    raw = build_map(ref, i_map, workers=args.workers, cache_dir=args.cache_dir)   # from the cache
    static = build_machine_mesh(ref)
    top = req.peak_power_w / (req.max_speed_rpm * 2 * math.pi / 60)
    rows, times = [], {}
    for name, rpm, torque in (("base", req.base_speed_rpm, req.peak_torque_nm), ("top", req.max_speed_rpm, top)):
        t1 = time.perf_counter()
        c, share = asked_stroke(
            lambda t: coupled_stroke(raw, ref, w, req.bus_voltage_v, rpm, t, static=static, workers=args.workers,
                                     cache_dir=args.cache_dir, uncoupled_fe=args.uncoupled_fe,
                                     max_passes=args.max_passes), torque)
        times[name] = time.perf_counter() - t1
        rows.append(_row(name, c, torque, share))

    print(f"{'point':5} {'rpm':>7} {'need':>7} {'ask %':>6} {'drive':>7} {'uncpl':>7} {'unc FE':>7} {'first':>7} {'coupled':>7} "
          f"{'rel %':>7} {'rip u':>6} {'rip c':>6} {'Irms u':>7} {'Irms c':>7} {'pass':>4} {'chg %':>6} {'res %':>6} {'str':>4}")
    for r in rows:
        if not r["reached"]:
            print(f"{r['point']:5} no stroke reaches {100 * r['ask_share']:.0f} % of {r['need_nm']:.2f} N·m")
            continue
        fe = r["uncoupled_fe_nm"]
        print(f"{r['point']:5} {r['rpm']:7.0f} {r['need_nm']:7.2f} {100 * r['ask_share']:6.1f} {r['drive_nm']:7.2f} {r['uncoupled_nm']:7.2f} "
              f"{'-' if fe is None else f'{fe:.2f}':>7} {r['first_pass_nm']:7.2f} {r['coupled_nm']:7.2f} "
              f"{100 * r['coupling_rel']:7.2f} {r['ripple_uncoupled']:6.3f} {r['ripple_coupled']:6.3f} "
              f"{r['i_rms_uncoupled_a']:7.1f} {r['i_rms_a']:7.1f} {r['passes']:4d} {100 * r['last_change']:6.2f}"
              f" {100 * r['flux_residual']:6.2f} {r['strength']:4.2f}"
              + ("  UNSETTLED" if r["unsettled"] else ""))
    q = inputs.design.machine.n_phases
    print(f"{'point':5} " + " ".join(f"{'Irms ' + 'ABCDEFGH'[j]:>7}" for j in range(q)) + f" {'asym %':>7}")
    for r in rows:
        if r["reached"]:
            print(f"{r['point']:5} " + " ".join(f"{x:7.3f}" for x in r["i_rms_phases_a"])
                  + f" {100 * r['mutual_asymmetry']:7.2f}")
    if args.json:
        args.json.write_text(json.dumps({
            "setup": str(args.setup), "srmapp": srmapp.__version__, "srmcore": srmcore.__version__,
            "winding": {"turns": w.turns, "paths": w.paths, "strands": w.strands, "current_a": w.current,
                        "resistance_ohm": w.resistance},
            "evaluate_s": t_eval, "coupled_s": times, "points": rows}, indent=2) + "\n")


if __name__ == "__main__":
    main()
