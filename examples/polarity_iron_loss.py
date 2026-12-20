"""Study H fixed-winding polarity comparison. Only --run starts field solves."""
import argparse
import hashlib
import json
import math
import shlex
import shutil
import subprocess
import sys
import time
import traceback
from importlib.metadata import version
from pathlib import Path

import numpy as np

import srmapp
import srmcore
from srmapp.case import FixedWinding, _fixed, evaluate_design, map_key, map_request, setup_document
from srmapp.drive.coupled import COUPLING_TOL, FLUX_TOL, coupled_stroke, fe_solve
from srmapp.evaluate import cached_raw_map
from srmapp.losses import range_notes, stroke_losses, thickness_notes_for
from srmapp.sizing.estimates import active_mass
from srmapp.stack import RATED_ALLOWANCE
from srmapp.turns import END_IMAGE_FACTOR, ripple_limited, turns_scale
from srmcore.maps import build_map, end_winding_inductance, with_end_winding
from srmcore.mesh import build_machine_mesh

if __package__:
    from .coupling_check import read_setup
    from .polarity_archive import replay
else:
    from coupling_check import read_setup
    from polarity_archive import replay

ROOT = Path(__file__).resolve().parents[1]
BATCH = ROOT / "docs/validation/coupling/full-accuracy-2"
SETUP = BATCH / "seed3-33c2faff1cb9-s0-full.srm-setup.json"
REFERENCE = BATCH / "seed3-33c2faff1cb9-s0-full.json"
REGIONS = ("stator_pole", "stator_yoke", "rotor_pole", "rotor_yoke")
POLARITIES = ("alternating", "grouped")


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, allow_nan=False).encode()).hexdigest()


def save(path, obj):
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, indent=2, allow_nan=False) + "\n")
    tmp.replace(path)


def code_hash():
    files = [Path(__file__).resolve(), ROOT / "examples/coupling_check.py", ROOT / "examples/polarity_archive.py"]
    for package in (srmapp, srmcore):
        base = ROOT / "src" / package.__name__
        if Path(package.__file__).resolve().parent != base:
            raise ValueError(f"wrong checkout for {package.__name__}: {package.__file__}")
        files.extend(base.rglob("*.py"))
    files.extend((ROOT / "src/srmcore/materials/data").glob("*.json"))
    return digest({str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in files})


def normalized(inputs):
    doc = setup_document(inputs)
    # The default grouped polarity is omitted by the normal setup exporter.
    doc["geometry"]["machine"]["coil_polarity"] = inputs.design.machine.coil_polarity
    return doc


def freeze(path):
    """Accept a copy of this study's auto setup. Preserve even limits outside the drive model."""
    if json.loads(path.read_text()) != json.loads(SETUP.read_text()):
        raise ValueError("setup differs from Study H 33c2faff1cb9-s0")
    original = read_setup(path)
    machine, req = original.design.machine, original.requirements
    record = json.loads(REFERENCE.read_text())
    old = {p["point"]: p for p in record["points"]}
    if len(record["points"]) != 2 or set(old) != set(points(req)):
        raise ValueError("expected two distinct archive points")
    for point, (rpm, need) in points(req).items():
        p = old[point]
        if (not p["reached"] or p["ask_share"] != 1 or p["unsettled"] or p["strength"] != 1
                or not math.isclose(p["required_nm"], need) or not math.isclose(p["rpm"], rpm)
                or not math.isclose(p["em_nm"], need * (1 + RATED_ALLOWANCE))):
            raise ValueError(f"{point} archive is not a settled full request")
    archived = record["winding"]
    fixed = FixedWinding(**{k: archived[k] for k in ("turns", "paths", "strands")})
    if (fixed != FixedWinding(turns=59, paths=2, strands=1) or original.winding != "auto"
            or machine.turns_per_pole != fixed.turns or machine.coil_polarity != "alternating"
            or req.wire_mode or original.design.mesh.preset != "full" or original.j_limit != 2e7
            or (req.bus_voltage_v, req.phase_current_a, req.switching_frequency_hz,
                req.winding_temperature_c) != (355, 170, 20000, 120)
            or (machine.materials.stator, machine.materials.rotor, machine.materials.coil)
            != ("10JNEX900", "10JNEX900", "aluminium_1350")):
        raise ValueError("Study H winding, limits or material mismatch")
    variants = {}
    for name in POLARITIES:
        m = machine.model_copy(update={"coil_polarity": name})
        d = original.design.model_copy(update={"machine": m})
        variants[name] = original.model_copy(update={"design": d, "winding": fixed})
    a, g = map(normalized, variants.values())
    g["geometry"]["machine"]["coil_polarity"] = "alternating"
    if g != a or map_key(original) != map_key(variants["alternating"]):
        raise ValueError("unexpected change in normalized inputs or reference map")
    return variants


def check_winding(w, archived, *, limited):
    if ((w.turns, w.paths, w.strands, w.wire) != (59, 2, 1, None)
            or not math.isclose(w.resistance, archived["resistance_ohm"], abs_tol=1e-7)
            or not math.isclose(w.resistance, 0.1006211, abs_tol=1e-7)):
        raise ValueError(f"resolved winding differs from archive: {w}")
    if limited and (not math.isclose(w.current, archived["current_a"], abs_tol=0.005)
                    or not math.isclose(w.current, 133.28, abs_tol=0.005)):
        raise ValueError(f"ripple-limited current differs from archive: {w.current} A")


def inputs_check(variants, archive_cache):
    archive = json.loads(REFERENCE.read_text())
    mass = active_mass(variants["alternating"].design.machine)
    meta = dict(inputs={}, maps={}, active_kg=mass.total, iron_kg=mass.iron, reference=digest(archive),
                code=code_hash(), python=sys.version, versions={lib: version(lib) for lib in
                ("numpy", "scipy", "gmsh", "h5py", "ngsolve", "srmcore")})
    meta["versions"]["srmapp"] = srmapp.__version__
    for name, inputs in variants.items():
        w = _fixed(inputs)
        check_winding(w, archive["winding"], limited=False)
        ref, i_map, _ = map_request(inputs)
        meta["inputs"][name] = digest(normalized(inputs))
        info = meta["maps"][name] = dict(key=map_key(inputs), map_current_a=i_map,
                                         resistance_ohm=w.resistance, device_a=w.current, ripple_limit_a=None)
        raw = cached_raw_map(ref, i_map, cache_dir=archive_cache)
        if raw is not None:
            end = end_winding_inductance(ref.machine, image_factor=END_IMAGE_FACTOR)
            limited, = ripple_limited([w], with_end_winding(raw, end), ref.machine, inputs.requirements)
            check_winding(limited, archive["winding"], limited=True)
            info["ripple_limit_a"] = limited.current
    if len({row["key"] for row in meta["maps"].values()}) != 2:
        raise ValueError("polarity map key collision")
    return meta


def points(req):
    return {"base": (req.base_speed_rpm, req.peak_torque_nm),
            "top": (req.max_speed_rpm, req.peak_power_w / (req.max_speed_rpm * math.pi / 30))}


def rejection(c, rpm, need):
    if c is None:
        return "no stroke at full request"
    if not math.isclose(c.required_nm, need) or not math.isclose(c.rpm, rpm):
        return "different speed or request"
    if c.unsettled or c.strength != 1 or not (0 <= c.last_change < COUPLING_TOL):
        return "unsettled or partial coupling"
    if not math.isfinite(c.flux_residual) or (c.passes > 1 and c.flux_residual >= FLUX_TOL):
        return "flux residual"
    if not math.isclose(c.loss_torque_nm, need * RATED_ALLOWANCE):
        return "different torque allowance"
    return None


def loss_summary(loss):
    if set(loss.iron) != set(REGIONS):
        raise ValueError("incomplete iron regions")
    watts = {k: float(r.hysteresis + r.classical + r.excess) for k, r in loss.iron.items()}
    if (not all(math.isfinite(w) and w >= 0 for w in watts.values())
            or not math.isclose(sum(watts.values()), loss.iron_w, abs_tol=1e-7)):
        raise ValueError("regional sum differs from total iron loss")
    return dict(regions_w=watts, iron_w=float(loss.iron_w), cut_edge_rel=list(loss.cut_edge_rel),
                warnings=range_notes(loss.sides), beyond_fit=any(s.beyond for s in loss.sides))


def comparison(a, g):
    regions = {k: g["regions_w"][k] - a["regions_w"][k] for k in REGIONS}
    largest = max(regions, key=lambda k: abs(regions[k])) if any(regions.values()) else None
    return dict(delta_regions_w=regions, largest_change=largest,
                delta_iron_w=g["iron_w"] - a["iron_w"], delta_em_nm=g["em_nm"] - a["em_nm"],
                delta_adjusted_nm=g["adjusted_nm"] - a["adjusted_nm"],
                delta_adjusted_w=g["adjusted_w"] - a["adjusted_w"])


def record_stroke(row, c, rpm, need):
    if c is not None:
        row.update(theta_on_rad=c.theta_on, theta_off_rad=c.theta_off, control_limit_a=c.current_limit,
                   passes=c.passes, unsettled=bool(c.unsettled), actual_request_nm=c.required_nm)
        for key in ("last_change", "flux_residual", "strength"):
            val = getattr(c, key)
            row[key] = float(val) if math.isfinite(val) else None
    reason = rejection(c, rpm, need)
    if reason:
        row.update(status="unresolved", reason=reason)
        return
    row.update(angles_rad=c.angles.tolist(), currents_a=c.currents.tolist(),
               em_nm=c.torque_coupled_nm + c.loss_torque_nm)


def measure(row, inputs, ref, static, w, options):
    angles = np.asarray(row["angles_rad"])
    currents = np.asarray(row["currents_a"])
    if (angles.ndim != 1 or not len(angles) or not np.isfinite(angles).all() or np.any(np.diff(angles) <= 0)
            or currents.shape != (len(angles), 4) or not np.isfinite(currents).all()):
        raise ValueError("expected one angle per four-phase sample")
    if row["mode"] == "imposed currents":
        # fe_solve takes phase amperes. stroke_losses takes reference-coil amperes.
        solve = fe_solve(static, ref, w, with_l_inc=False, **options)
        row["em_nm"] = float(np.mean(solve(angles, currents, None).torque))
    rms = np.sqrt(np.mean(currents**2, axis=0))
    peak = np.max(np.abs(currents), axis=0)
    j = float(rms.max() / (w.copper_area * w.paths))
    omega = row["rpm"] * math.pi / 30
    adjusted = row["em_nm"] - RATED_ALLOWANCE * row["need_nm"]
    row.update(rms_a=rms.tolist(), peak_a=peak.tolist(), j_rms_max_a_m2=j, rms_cap_met=j <= inputs.j_limit,
               within_winding_limit=bool(peak.max() <= w.current + 1e-8),
               adjusted_nm=adjusted, demand_ratio=adjusted / row["need_nm"],
               adjusted_w=adjusted * omega, em_w=row["em_nm"] * omega,
               allowance_nm=RATED_ALLOWANCE * row["need_nm"])
    k = turns_scale(ref.machine, w)
    loss = stroke_losses(static, ref, angles, currents * k, row["rpm"],
                         cut_process=inputs.requirements.cut_process, **options)
    row.update(loss_summary(loss))
    row["warnings"].extend(thickness_notes_for(ref))
    row["status"] = "complete"


def compare_archive(row, old):
    delta = {k: row[k] - old[name] for k, name in
             [("adjusted_nm", "coupled_nm"), ("theta_on_rad", "theta_on"),
              ("theta_off_rad", "theta_off"), ("control_limit_a", "current_limit_a")]}
    delta["max_abs_rms_a"] = float(np.max(np.abs(np.array(row["rms_a"]) - old["i_rms_phases_a"])))
    row["delta_from_archive"] = delta
    row["archive_matches"] = all(abs(value) <= 1e-8 for value in delta.values())


def refresh_comparisons(data):
    rows = data["rows"]
    for point in ("base", "top"):
        a = rows.get(f"alternating-{point}", {})
        if a.get("status") != "complete":
            continue
        changes = data["comparisons"][point] = {}
        for name, label in (("grouped", "driven"), ("imposed", "imposed currents")):
            g = rows.get(f"{name}-{point}", {})
            if g.get("status") == "complete":
                changes[label] = comparison(a, g)


def log(out, **event):
    with (out / "events.jsonl").open("a") as f:
        print(json.dumps(dict(time_s=time.time(), **event), allow_nan=False), file=f)


def report(data):
    lines = ["# Study H polarity comparison", "",
             "Simulated values. Imposed currents give no evidence of voltage feasibility.",
             "Adjusted torque subtracts 12% of demand once. Iron loss is reported separately.",
             "Equal-output efficiency and thermal ratings remain open.", "",
             "| Point | Mode | EM N·m | Adjusted N·m | Demand ratio | Adjusted kW | stator teeth W | "
             "stator yoke W | rotor teeth W | rotor yoke W | Iron W |",
             "|---|---|---|---|---|---|---|---|---|---|---|"]
    warnings = []
    for key, row in data["rows"].items():
        if row["status"] != "complete":
            warnings.append(f"- {key} unresolved. {row['reason']}")
            continue
        values = [row["em_nm"], row["adjusted_nm"], row["demand_ratio"], row["adjusted_w"] / 1000,
                  *(row["regions_w"][k] for k in REGIONS), row["iron_w"]]
        lines.append(f"| {key} | {row['mode']} | " + " | ".join(f"{n:.4f}" for n in values) + " |")
        if row.get("archive_matches") is False:
            warnings.append(f"- Archive difference at {key}. Check the deltas in `results.json` before use.")
        if not row["rms_cap_met"] or not row["within_winding_limit"]:
            warnings.append(f"- {key} exceeds a sampled current limit.")
        warnings.extend(f"- {key} — {w}" for w in row["warnings"])
    lines.extend(["", "## Grouped minus alternating", ""])
    for point, changes in data["comparisons"].items():
        for label, delta in changes.items():
            largest = delta["largest_change"]
            region = (f"Largest change in {largest} ({delta['delta_regions_w'][largest]:+.2f} W)."
                      if largest else "No regional change.")
            lines.append(f"- {point}, {label} — {delta['delta_adjusted_nm']:+.4f} N·m, "
                         f"{delta['delta_iron_w']:+.2f} W iron. {region}")
    return "\n".join([*lines, "", *warnings]) + "\n"


def replay_archive(inputs, cache, out, identity):
    archive = json.loads(REFERENCE.read_text())
    rows = {}
    for old in archive["points"]:
        point = old["point"]
        rpm, need = points(inputs.requirements)[point]
        c, keys, work = replay(inputs, cache, rpm, need)
        row = rows[point] = dict(rpm=rpm, need_nm=need, stroke_keys=keys, work=work)
        record_stroke(row, c, rpm, need)
        if row.get("status") == "unresolved":
            raise ValueError(f"{point}: {row['reason']}")
        row.update(rms_a=c.i_rms_phases.tolist(), peak_a=np.abs(c.currents).max(axis=0).tolist(),
                   adjusted_nm=c.torque_coupled_nm, adjusted_w=c.torque_coupled_nm * rpm * math.pi / 30)
        compare_archive(row, old)
        print(point, row["delta_from_archive"], work)
    save(out / "archive-replay.json", dict(identity=identity, alternating=rows))
    return int(any(not r["archive_matches"] for r in rows.values()))


def check_space(out):
    if shutil.disk_usage(out).free < 60_000_000_000:
        raise OSError("less than 60 GB free on the experiment disk")


def run(variants, out, cache, workers, identity):
    archive = json.loads(REFERENCE.read_text())
    baseline = {p["point"]: p for p in archive["points"]}
    path = out / "results.json"
    data = json.loads(path.read_text()) if path.exists() else dict(identity=identity, rows={}, comparisons={})
    if data["identity"] != identity:
        raise ValueError("results identity mismatch")
    rows = data["rows"]
    if path.exists() and data.get("rows_digest") != digest(rows):
        raise ValueError("damaged results, use a fresh output directory")
    for name, inputs in variants.items():
        req = inputs.requirements
        tasks = [(mode, point, rpm, need) for point, (rpm, need) in points(req).items()
                 for mode in ([name] if name == "alternating" else [name, "imposed"])
                 if rows.get(f"{mode}-{point}", {}).get("status") != "complete"]
        if not tasks:
            continue
        options = dict(cache_dir=cache / identity / name, workers=workers)
        t0 = time.perf_counter()
        check_space(out)
        log(out, evaluating=name)
        e = evaluate_design(inputs, thermal=False, **options)
        if e.status != "ok" or e.winding is None:
            raise ValueError(f"{name} evaluation failed: {e.status} {e.error}")
        w = e.winding
        check_winding(w, archive["winding"], limited=True)
        ref, i_map, _ = map_request(inputs)
        raw = build_map(ref, i_map, **options)
        static = build_machine_mesh(ref)
        log(out, evaluated=name, elapsed_s=time.perf_counter() - t0, current_a=w.current,
            resistance_ohm=w.resistance, cache=str(options["cache_dir"]))
        for mode, point, rpm, need in tasks:
            key = f"{mode}-{point}"
            t0 = time.perf_counter()
            row = dict(polarity=name, rpm=rpm, need_nm=need, winding_limit_a=w.current,
                       mode="imposed currents" if mode == "imposed" else "driven")
            check_space(out)
            log(out, starting=key)
            try:
                if mode == "imposed":
                    a = rows[f"alternating-{point}"]
                    if a.get("status") != "complete":
                        row.update(status="unresolved", reason="missing settled alternating reference")
                    else:
                        row.update(angles_rad=a["angles_rad"], currents_a=a["currents_a"])
                else:
                    c = coupled_stroke(raw, ref, w, req.bus_voltage_v, rpm, need, static=static,
                                       max_passes=12, **options)
                    record_stroke(row, c, rpm, need)
                if "status" not in row:
                    measure(row, inputs, ref, static, w, options)
                    if mode == "alternating":
                        compare_archive(row, baseline[point])
                digest(row)  # Reject non-finite results before marking this point reusable.
            except Exception as error:
                log(out, failed=key, traceback=traceback.format_exc())
                row.update(status="unresolved", reason=str(error))
                row = json.loads(json.dumps(row), parse_constant=lambda _: None)
            row["elapsed_s"] = time.perf_counter() - t0
            rows[key] = row
            data["rows_digest"] = digest(rows)
            log(out, finished=key, result=row if row["status"] != "complete" else row["status"])
            refresh_comparisons(data)
            save(path, data)
            print(key, row["status"], row.get("reason", ""), flush=True)
        del static, raw, e
    refresh_comparisons(data)
    summary = report(data)
    (out / "comparison.md").write_text(summary)
    print(summary)
    return 0 if all(r["status"] == "complete" for r in rows.values()) else 1


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--setup", type=Path, default=SETUP)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--cache-dir", type=Path, help="dedicated field cache (default OUTPUT/cache)")
    parser.add_argument("--archive-cache", type=Path, help="optional read-only maps for ripple checks")
    parser.add_argument("--workers", type=int, default=1)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--check-inputs", action="store_true", help="no finite-element solves (default)")
    group.add_argument("--replay-archive", action="store_true", help="read stored alternating strokes only")
    group.add_argument("--run", action="store_true", help="start or resume the long comparison")
    args = parser.parse_args(argv)
    if args.workers < 1:
        parser.error("use at least one worker")
    t0 = time.perf_counter()
    variants = freeze(args.setup)
    meta = inputs_check(variants, args.archive_cache)
    out = args.output.resolve()
    cache = (args.cache_dir or out / "cache").resolve()
    if not cache.is_relative_to(out) or cache == out:
        raise ValueError("use a dedicated cache inside the output directory")
    out.mkdir(parents=True, exist_ok=True)
    manifest = out / "manifest.json"
    identity = digest(meta)
    if manifest.exists():
        if json.loads(manifest.read_text())["identity"] != identity:
            raise ValueError("experiment identity changed, use a fresh output directory")
    else:
        if any(out.iterdir()):
            raise ValueError("choose an empty output directory")
        head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
        save(manifest, dict(meta, identity=identity, git=head, executable=sys.executable,
                            packages=[srmapp.__file__, srmcore.__file__], diff=["geometry.machine.coil_polarity"]))
    for name, inputs in variants.items():
        path = out / f"{name}.srm-setup.json"
        if not path.exists():
            save(path, normalized(inputs))
        if read_setup(path) != inputs or digest(json.loads(path.read_text())) != meta["inputs"][name]:
            raise ValueError(f"derived setup differs: {path}")
    print(out, identity, json.dumps(meta["maps"]), flush=True)
    cmd = [sys.executable, sys.argv[0], *(sys.argv[1:] if argv is None else argv)]
    log(out, command=shlex.join(cmd), cwd=str(Path.cwd()), check_s=time.perf_counter() - t0)
    if not args.run and not args.replay_archive:
        return 0
    try:
        if args.replay_archive:
            return replay_archive(variants["alternating"], args.archive_cache, out, identity)
        return run(variants, out, cache, args.workers, identity)
    except BaseException:
        log(out, aborted=traceback.format_exc())
        raise
    finally:
        log(out, elapsed_s=time.perf_counter() - t0)


if __name__ == "__main__":
    sys.exit(main())
