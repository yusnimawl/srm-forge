"""Observe production search and reconcile an independent queue reconstruction."""

import inspect
import math
import sys
from collections import Counter, defaultdict
from dataclasses import replace
from unittest.mock import patch

from srmapp import pipeline as p
from srmapp.bike_search import BikeSpec
from srmapp.sizing import generator as g
from srmapp.sizing.estimates import active_length, coil_side_area
from srmapp.sizing.winding import density_windings
from srmapp.study import (
    DesignLine,
    pick_finalists,
    read_lines,
    requirements_for,
    run_hash,
    settings_for,
)

from .common import OUT, PIN, ROOT, batch, digest, read, require, save, sha, write
from .identity import LOG


def preset(bus):
    spec = BikeSpec.model_validate(read(ROOT / "examples/bike_search.json")).to_study(
        "Audit"
    )
    req = requirements_for(spec, 15, "jacket")
    cfg = settings_for(spec, 0)
    if bus != 300:
        req = req.model_copy(update={"bus_voltage_v": float(bus), "max_mass_kg": 7.0})
        cfg = replace(
            cfg,
            materials=cfg.materials.model_copy(update={"coil": "aluminium_1350"}),
            coil_polarity="alternating",
            j_limit=20e6,
        )
    return req, cfg


def draws(req, cfg):
    # Observe every raw draw including failures before production assigns an ID.
    lines, start = inspect.getsourcelines(g.sample_candidates)
    marks = {}
    for n, line in enumerate(lines, start):
        for rule in ("validator", "length", "fit"):
            if f'dropped["{rule}"] +=' in line:
                marks[n] = rule
        if "kept.append(" in line:
            marks[n] = "generated"
    seen = []

    def trace(frame, event, arg):
        if frame.f_code != g.sample_candidates.__code__:
            return None
        if event == "line" and frame.f_lineno in marks:
            f = frame.f_locals
            outcome = marks[frame.f_lineno]
            parent = digest([cfg.seed, f["ns"], f["nr"], f["m"], f["u"].tolist()])
            seen.append(
                {
                    "source": PIN,
                    "attempt": len(seen),
                    "parent": parent,
                    "family": f"{f['ns']}/{f['nr']}",
                    "outcome": outcome,
                    "source_line": frame.f_lineno,
                }
            )
        return trace

    previous = sys.gettrace()
    try:
        sys.settrace(trace)
        cs, drops, excluded = p.search_candidates(req, cfg)
    finally:
        sys.settrace(previous)
    counts = Counter(r["outcome"] for r in seen)
    require(
        counts["generated"] == len(cs)
        and all(counts[k] == v for k, v in drops.items()),
        "draw count",
    )
    for q, c in zip((r for r in seen if r["outcome"] == "generated"), cs, strict=True):
        q["id"] = c.id
    return cs, seen, excluded


def terminal(rule, reason=""):
    if rule == "map":
        return "deferred"
    if rule in {"quota", "budget"}:
        return "budget cut"
    if rule == "missing":
        return "missing input"
    if rule == "failure":
        return "numerical failure"
    if rule == "stress domain":
        return "unsupported physics"
    return "screen reject" if reason else "unresolved"


def order(passing, limit, cap, feasible):
    queues = defaultdict(list)
    for r in sorted(passing, key=lambda x: (x["late"], x["order_kg"])):
        queues[r["family"]].append(r)
    seq = []
    accepted = Counter()
    while len(seq) < limit:
        active = [
            k for k, v in queues.items() if v and (cap is None or accepted[k] < cap)
        ]
        if not active:
            break
        for k in sorted(active, key=lambda k: queues[k][0]["order_kg"]):
            if len(seq) >= limit:
                break
            seq.append(queues[k].pop(0)["id"])
            accepted[k] += int(feasible)
    return seq, accepted


def trace_population(bus):
    req, cfg = preset(bus)
    cs, attempts, excluded = draws(req, cfg)
    again, drops, rejected = p.search_candidates(req, cfg)
    require(
        [c.id for c in cs] == [c.id for c in again]
        and excluded == rejected
        and len({c.id for c in cs}) == len(cs),
        "repeat or duplicate",
    )
    parents = {r["id"]: r["parent"] for r in attempts if r["outcome"] == "generated"}
    decisions = []
    summary = []
    families = []
    target = cfg.stack_target
    for ns, nr, phases in cfg.pole_sets:
        k = f"{ns}/{nr}"
        lim = p.frequency_limit(nr, req)
        require((k in excluded) == (lim.status == "fail"), "frequency")
        families.append(
            {
                "bus": bus,
                "family": k,
                "phases": phases,
                "hz": lim.value,
                "limit_hz": lim.limit,
                "margin_hz": lim.limit - lim.value,
                "outcome": "unsupported physics" if k in excluded else "sampled",
                "reason": lim.note,
            }
        )
    for c in cs:
        m = c.design.machine
        stage = p.stage1(req, m, cfg.resolved_margin, cfg.j_peak, cfg.peak_cap)
        family = f"{m.n_stator_poles}/{m.n_rotor_poles}"
        base = {
            "run": bus,
            "family": family,
            "id": c.id,
            "parent": parents[c.id],
            "source": PIN,
        }

        def record(step, rule, v, unit, limit, sign=1, status=None, note="", base=base):
            margin = None if v is None or limit is None else sign * (v - limit)
            decisions.append(
                {
                    **base,
                    "stage": step,
                    "rule": rule,
                    "input": v,
                    "units": unit,
                    "threshold": limit,
                    "margin": margin,
                    "outcome": status
                    or ("pass" if margin is None or margin >= 0 else "fail"),
                    "reason": note,
                }
            )

        ws = density_windings(m, req, cfg.j_peak, 500, cfg.peak_cap)
        need = cfg.resolved_margin * req.peak_torque_nm
        record(
            "stage1",
            "iron mass",
            stage.mass.iron,
            "kg",
            req.max_mass_kg,
            -1,
            note="at top stack, winding excluded",
        )
        record("stage1", "active length", active_length(m), "m", req.max_length_m, -1)
        record(
            "stage1",
            "winding MMF",
            stage.mmf,
            "A turn",
            0,
            status="pass" if stage.mmf > 0 else "fail",
            note="positive required",
        )
        record(
            "stage1",
            "winding fit",
            len(ws),
            "choices",
            1,
            note=f"coil side {coil_side_area(m):.9g} m2",
        )
        mat = g.load_material(m.materials.stator)
        record(
            "stage1",
            "saturation polarization",
            mat.saturation_polarisation,
            "T",
            None,
            status="input",
            note="1.1 flux allowance in optimistic rectangle",
        )
        record("stage1", "torque upper", stage.torque_upper, "Nm", need)
        detail = {
            **base,
            "top_m": m.stack_length,
            "lower_m": None,
            "mass_kg": stage.mass.total,
            "late": None,
            "order_kg": None,
            "terminal": "",
            "reason": stage.reason,
            "review": True,
        }
        if not stage.passes:
            detail["terminal"] = terminal("stage1", stage.reason)
        else:
            checked = p.at_stack(m, p.lower_stack(m, stage, req, target))
            detail["lower_m"] = checked.stack_length
            for lim in p.hard_limits(req, checked):
                record(
                    "limits",
                    lim.name,
                    lim.value,
                    {
                        "bending": "rpm",
                        "rotor_stress": "factor",
                        "iron_frequency": "Hz",
                        "bearing_speed": "rpm",
                    }[lim.name],
                    lim.limit,
                    -1 if lim.name in ("bearing_speed", "iron_frequency") else 1,
                    lim.status,
                    lim.note,
                )
                if lim.status == "fail" or (
                    lim.status == "not_run" and lim.name in p.SEARCH_REQUIRES_PASS
                ):
                    reason = (
                        "missing"
                        if lim.status == "not_run"
                        else "stress domain"
                        if lim.value is None
                        else "limits"
                    )
                    detail["terminal"] = terminal(reason, lim.note)
                    detail["reason"] += lim.name + " "
            if not detail["terminal"]:
                detail["order_kg"] = p.active_mass(
                    p.at_stack(m, p.stack_estimate(m, stage, req, target))
                ).total
                detail["late"] = bool(stage.torque_upper * p.BOUND_SHARE < need)
                record(
                    "rank",
                    "bound share",
                    stage.torque_upper * p.BOUND_SHARE,
                    "Nm",
                    need,
                    status="late" if detail["late"] else "early",
                    note="order only",
                )
                record(
                    "rank",
                    "estimated mass",
                    detail["order_kg"],
                    "kg",
                    None,
                    status="order",
                )
        summary.append(detail)
    passing = [r for r in summary if not r["terminal"]]
    for assumed in (False, True):
        seq, counts = order(passing, cfg.shortlist, cfg.per_pole_set, assumed)
        requests = []

        class Prior:
            def get(self, key, requests=requests, assumed=assumed):
                requests.append(key)
                return p.PriorEvaluation("ok", assumed)

        with patch.object(
            p, "evaluate_stage2", side_effect=AssertionError("unexpected map")
        ):
            observed = p.run_search(req, cfg, done=Prior())
        require(
            seq == requests
            and observed.stage1_rejected == len(cs) - len(passing)
            and observed.dropped == drops
            and observed.dropped_pole_sets == excluded,
            "queue",
        )
        for r in passing:
            chosen = r["id"] in seq
            quota = (
                cfg.per_pole_set is not None and counts[r["family"]] >= cfg.per_pole_set
            )
            code = "map" if chosen else "quota" if quota else "budget"
            r["quota_fixture" if assumed else "budget_fixture"] = (
                seq.index(r["id"]) + 1 if chosen else code
            )
            if not assumed:
                r.update(
                    terminal=terminal(code), reason="map deferred" if chosen else code
                )
            decisions.append(
                {
                    **{k: r[k] for k in ("run", "family", "id", "parent", "source")},
                    "stage": "quota fixture" if assumed else "budget fixture",
                    "rule": "round robin",
                    "input": counts[r["family"]] if assumed else len(seq),
                    "units": "feasible in family" if assumed else "requests",
                    "threshold": cfg.per_pole_set if assumed else cfg.shortlist,
                    "margin": cfg.per_pole_set - counts[r["family"]]
                    if assumed
                    else cfg.shortlist - len(seq),
                    "outcome": code,
                    "reason": "all feasible" if assumed else "none feasible",
                }
            )
    by_id = {c.id: c for c in cs}
    for r in summary:
        r["empty_cache"] = None
        if r["terminal"] == "deferred":
            c = by_id[r["id"]]
            stage = p.stage1(
                req, c.design.machine, cfg.resolved_margin, cfg.j_peak, cfg.peak_cap
            )
            result = p.evaluate_stage2(
                c,
                req,
                stage,
                grid=cfg.grid,
                cache_dir=batch() / "empty",
                map_cached_only=True,
            )
            require(result.status == "map_missing", "unknown cache")
            r["empty_cache"] = result.status
        r.setdefault("quota_fixture", None)
        r.setdefault("budget_fixture", None)
    for f in families:
        section = [r for r in summary if r["family"] == f["family"]]
        draws_for_set = [x for x in attempts if x["family"] == f["family"]]
        f.update(
            attempts=len(draws_for_set),
            generated=len(section),
            pre_map=sum(bool(r["order_kg"]) for r in section),
            requested=sum(r["terminal"] == "deferred" for r in section),
            rejected=sum(r["terminal"] == "screen reject" for r in section),
            unknown=sum(
                r["terminal"] in {"unsupported physics", "missing input"}
                for r in section
            ),
            budget=sum(r["terminal"] == "budget cut" for r in section),
        )
        require(
            f["generated"]
            == f["requested"] + f["rejected"] + f["unknown"] + f["budget"],
            "ID reconciliation",
        )
    return (
        {
            "hash": run_hash(req, cfg),
            "inputs": req.model_dump(mode="json"),
            "settings": repr(cfg),
            "dropped": drops,
            "excluded": excluded,
        },
        families,
        summary,
        decisions,
        [
            dict(run=bus, id="", **{k: v for k, v in r.items() if k != "id"})
            | {"id": r.get("id", "")}
            for r in attempts
        ],
    )


def history():
    pools = defaultdict(list)
    rated = {}
    for r in read_lines(LOG):
        k = (r["ratio"], r["cooling"])
        if r["kind"] == "design":
            pools[k].append(r)
        elif r["kind"] == "rated":
            rated[(*k, r["id"])] = r
    for (ratio, cooling), pool in pools.items():
        seen = {}
        for r in pool:
            seen.setdefault(r["id"], DesignLine.from_dict(r))
        picks = pick_finalists(list(seen.values()), 5)
        chosen = [x.data["id"] for x in picks]
        section = [x.data.get("cross_section") or x.data["id"] for x in picks]
        prior = set()
        for r in pool:
            key = r["id"]
            actual = rated.get((ratio, cooling, key))
            if key in prior:
                reason = "duplicate ID"
            elif r["status"] != "ok":
                reason = (
                    "no winding"
                    if r["status"] == "no_winding"
                    else "numerical or evaluation failure"
                )
            elif not r["feasible"]:
                reason = "failed feasibility"
            elif r["em_peak_kw_per_kg"] is None or not math.isfinite(
                r["em_peak_kw_per_kg"]
            ):
                reason = "missing score"
            elif key in chosen:
                reason = "shortlist"
            elif (r.get("cross_section") or key) in section:
                reason = "duplicate section"
            else:
                reason = "rank cut"
            prior.add(key)
            yield {
                "ratio": ratio,
                "cooling": cooling,
                "seed": r["seed"],
                "source": r["srmapp_version"],
                "parent": r["run_hash"],
                "id": key,
                "family": str(r["pole_set"]),
                "turns": (r.get("winding") or {}).get("turns"),
                "paths": (r.get("winding") or {}).get("paths"),
                "limit_a": (r.get("winding") or {}).get("current_a"),
                "status": r["status"],
                "feasible": r["feasible"],
                "failed_limits": str(r["failed_limits"]),
                "missing_limits": str(r["not_run_limits"]),
                "score_kw_kg": r["em_peak_kw_per_kg"],
                "loss_w_kg": r["continuous_loss_w_per_kg"],
                "mass_kg": r["mass_kg"],
                "terminal": reason,
                "order": chosen.index(key) + 1 if reason == "shortlist" else None,
                "archived_rank": actual["rank"] if actual else None,
                "rating": actual["status"] if actual else None,
            }


def run(path):
    require(
        sha(LOG) == read(OUT / "identity.json")["source_sha256"][LOG.name],
        "legacy input",
    )
    data = [trace_population(v) for v in [295, 300, 355]]
    meta, families, summary, decisions, attempts = zip(*data, strict=True)
    for name, groups in zip(
        ["families", "outcomes", "rules", "draws"],
        [families, summary, decisions, attempts],
        strict=True,
    ):
        save(path / (name + ".csv"), (r for group in groups for r in group))
    old = list(history())
    save(path / "shortlist.csv", old)
    write(
        path / "audit.json",
        {
            "revision": PIN,
            "scenarios": digest(read(OUT / "drive/layouts.json")),
            "runs": meta,
            "history": dict(Counter(q["terminal"] for q in old)),
            "per_run": [
                dict(Counter(q["terminal"] for q in group)) for group in summary
            ],
        },
    )
    print(len(old), [len(group) for group in summary])


if __name__ == "__main__":
    run(batch())
