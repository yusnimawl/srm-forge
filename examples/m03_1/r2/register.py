"""Only archived decisions, input geometry, winding fit and admissible intervals."""

import math
from collections import Counter
from dataclasses import asdict

from srmapp.sizing.estimates import mean_turn_length
from srmapp.sizing.stage1 import torque_upper_bound
from srmapp.sizing.winding import density_windings
from srmcore.mesh.settings import resolve_mesh_settings

from ..audit import g, p, preset
from ..common import OUT, batch, digest, read, require, save, sha, table, write
from ..pairs import seal
from .cost import PIN

SEED = 20270102


def factor(cfg):
    if not cfg.stack_solve:
        return None
    if cfg.stack_target_override is not None:
        return cfg.stack_target_override
    grade = max(
        g.load_material(x).confidence
        for x in (cfg.materials.stator, cfg.materials.rotor)
    )
    margin = (
        cfg.margin
        if cfg.margin is not None
        else 1 + p.JS_STEP + p.GRADE_ALLOWANCE[grade]
    )
    return max(margin, 1 + p.TORQUE_FLOOR) * (1 + cfg.rated_allowance)


def verify_pools():
    seal()
    ids = set()
    parents = set()
    for group, n in [("audit", 300), ("calibration", 60), ("development", 120)]:
        rows = table(OUT / "pools" / (group + ".csv"))
        require(len(rows) == n and all(r["pool"] == group for r in rows), "pool")
        ids.update(r["id"] for r in rows)
        parents.update(r["parent"] for r in rows)
    require(len(ids) == len(parents) == 480, "pool collision")
    return ids | parents


def make_case(c, req, cfg, r, target, overlap):
    m = c.design.machine
    L = m.stack_length
    stage = p.stage1(req, m, cfg.resolved_margin, cfg.j_peak, cfg.peak_cap)
    require(
        math.isclose(float(r["top_m"]), L)
        and (stage.passes or stage.reason == r["reason"]),
        "replay",
    )
    mass = stage.mass
    lo = L * target / stage.torque_upper if stage.torque_upper else math.inf
    end = mass.copper * (1 - 2 * L / mean_turn_length(m))
    hi = min(L, L * (6.9999 - end) / (mass.total - end))
    child = p.at_stack(m, max(1e-6, hi))
    wounded = p.active_mass(child)
    original = r["reason"].startswith("iron mass ")
    status = "mass" if original else "survivor" if r["order_kg"] else "other reject"
    missed = mass.iron / 7 - 1
    category = (
        ("near" if missed <= 0.05 else "deep" if missed > 0.20 else "intermediate")
        if original
        else status
    )
    why = ""
    if status == "other reject":
        why = r["reason"]
    elif lo > hi:
        why = "no wound overlap"
    elif not original and hi < L:
        why = "survivor requires shorter stack"
    limits = p.hard_limits(req, child)
    bad = [lim.name + " " + lim.status for lim in limits if lim.status != "pass"]
    if bad and not why:
        why = ", ".join(bad)
    options = density_windings(child, req, cfg.j_peak, 500, cfg.peak_cap)
    w = None
    if options:
        # Same effective series turns per phase as H adjusted for pole pitch.
        preferred = 29.5 * m.n_phases / 4 * 6 / m.n_rotor_poles
        w = min(options, key=lambda a: (abs(a.turns / a.paths - preferred), -a.paths))
        require(math.isclose(w.copper_mass, wounded.copper), "metal")
        child = child.model_copy(update={"turns_per_pole": w.turns})
    else:
        why = why or "no winding"
    d = c.design.model_copy(update={"machine": child})
    try:
        g.require_valid(d)
        g.build_outline(child)
    except g.InputError:
        why = why or "geometry"
    band = resolve_mesh_settings(child, d.mesh).band_divisions
    allowed = [
        n
        for n in range(36, 81)
        if n % m.n_phases == 0 and band % (m.n_rotor_poles * n) == 0
    ]
    if not allowed:
        why = why or "no compatible stations"
    fixed = torque_upper_bound(child, w.coil_current * w.turns) if w else 0
    child_hash = digest(child.model_dump(mode="json"))
    child_id = digest([r["parent"], child_hash, asdict(w) if w else None])
    row = {
        "family": r["family"],
        "id": c.id,
        "parent": r["parent"],
        "original_geometry": digest(m.model_dump(mode="json")),
        "source": r["source"],
        "terminal": r["terminal"],
        "reason": r["reason"],
        "class": category,
        "overlap": overlap,
        "top_m": L,
        "lower_m": lo if math.isfinite(lo) else None,
        "upper_wound_m": hi,
        "top_iron_kg": mass.iron,
        "top_active_kg": mass.total,
        "top_bound_nm": stage.torque_upper,
        "end_kg": end,
        "variant_kg": wounded.total,
        "metal_kg": wounded.copper,
        "variant_geometry": child_hash,
        "variant": child_id,
        "shortened": hi < L,
        "turns": w.turns if w else None,
        "paths": w.paths if w else None,
        "fixed_peak_bound_nm": fixed,
        "band": band,
        "stations": min(allowed, key=lambda x: (abs(x - 52), -x)) if allowed else None,
        "exclusion": why,
    }
    return row, {
        "design": d.model_dump(mode="json"),
        "winding": asdict(w) if w else None,
        "limits": [asdict(lim) for lim in limits],
    }


def run(path):
    reserved = verify_pools()
    req, cfg = preset(295)
    ratio = factor(cfg)
    require(
        ratio == cfg.stack_target
        and req.base_speed_rpm == 6630
        and req.model_dump(mode="json")
        == read(OUT / "audit/audit.json")["runs"][0]["inputs"],
        "audit settings",
    )
    target = ratio * req.peak_torque_nm
    rules = {}
    for r in table(OUT / "audit/rules.csv"):
        if r["run"] == "295" and r["stage"] == "stage1":
            rules.setdefault(r["id"], {})[r["rule"]] = float(r["input"])
    top = {r["id"]: r for r in table(OUT / "audit/outcomes.csv") if r["run"] == "295"}
    cs, _, excluded = p.search_candidates(req, cfg)
    require(
        len(cs) == len(top) == len(rules) == 200 and set(top) == {c.id for c in cs},
        "population",
    )
    checked = rejected = 0
    counts = Counter()
    rows = []
    cases = {}
    for c in cs:
        r = top[c.id]
        q = rules[c.id]
        torque = q["torque upper"]
        if r["lower_m"] and float(r["lower_m"]) < float(r["top_m"]):
            require(
                math.isclose(
                    torque * float(r["lower_m"]) / float(r["top_m"]),
                    target,
                    rel_tol=1e-8,
                ),
                "lower",
            )
            checked += 1
        iron = r["reason"].startswith("iron mass ")
        rejected += int(iron)
        overlap = (
            iron
            and torque >= target
            and q["iron mass"] * target / torque <= req.max_mass_kg
        )
        if overlap:
            counts[r["family"]] += 1
        row, case = make_case(c, req, cfg, r, target, overlap)
        require(not {row["variant"], row["parent"], row["id"]} & reserved, "reserved")
        rows.append(row)
        cases[c.id] = case
    require(
        (checked, rejected, counts) == (33, 131, {"6/4": 26, "8/6": 40, "12/8": 49}),
        "archived concern",
    )
    save(path / "intervals.csv", rows)
    write(
        path / "check.json",
        {
            "revision": PIN,
            "factor": ratio,
            "margin": cfg.resolved_margin,
            "override": cfg.stack_target_override,
            "floor": p.TORQUE_FLOOR,
            "allowance": cfg.rated_allowance,
            "target_nm": target,
            "lower_checks": checked,
            "iron_rejected": rejected,
            "overlap": counts,
            "excluded": excluded,
            "audit_sha": sha(OUT / "pools/audit.csv"),
            "calibration_sha": sha(OUT / "pools/calibration.csv"),
        },
    )
    short = [r for r in rows if not r["exclusion"]]
    print(checked, rejected, counts)
    print(Counter((r["family"], r["class"]) for r in short))
    print(Counter(r["exclusion"] for r in rows if r["class"] == "survivor"))
    write(path / "candidates.json", {r["id"]: cases[r["id"]] for r in short})


if __name__ == "__main__":
    run(batch())
