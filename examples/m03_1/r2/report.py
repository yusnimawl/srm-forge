"""Development-only joins. Do not promote a result across stacks or windings."""

from collections import Counter

import numpy as np

from ..audit import g, p, preset
from ..common import CACHE, OUT, batch, digest, read, require, save, table, write
from ..reduce import close, write_records
from ..registration import FAMILIES
from .cost import DEST, WORK
from .register import verify_pools
from .series import completed


def diagnostic():
    req, cfg = preset(295)
    known = {r["original_geometry"]: r["id"] for r in table(DEST / "intervals.csv")}
    old = {r["id"]: r for r in table(OUT / "pools/diagnostics.csv")}
    for d in table(OUT / "pools/development.csv"):
        require(d["pool"] == "development", "development only")
        previous = old[d["id"]]
        family = next(f for f in FAMILIES if f"{f[0]}/{f[1]}" == d["family"])
        u = np.array([float(d[f"u{i}"]) for i in range(8)])

        def make(top, u=u, family=family):
            return g._machine(
                u,
                *family,
                0.08,
                0.20,
                req.max_speed_rpm,
                cfg.materials,
                0.0001,
                0.18,
                top,
            ).model_copy(update={"coil_polarity": "alternating"})

        row = {
            "family": d["family"],
            "id": d["id"],
            "parent": d["parent"],
            "sampled": previous["geometry"],
            "diagnostic": previous["status"],
            "production_id": known.get(previous["geometry"]),
            "identity": "unresolved",
            "counterfactual": "frequency excluded",
        }
        require(
            digest(make(False).model_dump(mode="json")) == previous["geometry"],
            "diagnostic hash",
        )
        if p.frequency_limit(family[1], req).status != "fail":
            try:
                m = make(True)
                top = g._stack_top(m, req.max_length_m)
                require(top > 0, "length")
                m = p.at_stack(m, top)
                g.require_valid(
                    g.Design(machine=m, mesh=g.MeshSettings(preset=cfg.preset))
                )
                g.build_outline(m)
                m = p.at_stack(m, g.bending_stack_top(m, req, top) or top)
                g.require_valid(
                    g.Design(machine=m, mesh=g.MeshSettings(preset=cfg.preset))
                )
                st = p.stage1(req, m, cfg.resolved_margin, cfg.j_peak, cfg.peak_cap)
                row.update(
                    top_geometry=digest(m.model_dump(mode="json")),
                    top_m=m.stack_length,
                    counterfactual=st.reason or "pre-map survivor",
                )
                if st.passes:
                    lower = p.at_stack(m, p.lower_stack(m, st, req, cfg.stack_target))
                    failed = [
                        x.name
                        for x in p.hard_limits(req, lower)
                        if x.status == "fail"
                        or x.status == "not_run"
                        and x.name in p.SEARCH_REQUIRES_PASS
                    ]
                    if failed:
                        row["counterfactual"] = "limits " + ",".join(failed)
            except g.InputError:
                row["counterfactual"] = "invalid geometry"
        if row["production_id"]:
            row["identity"] = "matched geometry only"
        yield row


def measured(q):
    r = q["data"]
    row = {
        "settled": r["settled"],
        "valid": r["valid"],
        "gate": r["gate"],
        "change": r["change"],
        "residual": r["residual"],
        "passes": r["passes"],
        "stations": r["count"],
        "band": r["band"],
        "field_s": r["seconds_field"],
        "fast_em_w": q["fast_em_w"],
        "command": digest(q["control"]),
        "on_deg": q["control"]["on_deg"],
        "off_deg": q["control"]["off_deg"],
        "cap_a": q["control"]["cap_a"],
        "fast_j": q["fast"]["max_j_a_mm2"],
        "device_rms_a": "unknown",
        "hot_10s": "unknown",
        "reason": r.get("error", ""),
    }
    if not r["settled"]:
        return row
    powers = r["shaft_w"]
    checks = [r[k] for k in ("sampled", "steps360", "steps720")]
    reasons = []
    if not all(t["current_ok"] for t in checks):
        reasons.append("current")
    if not all(t["modes_ok"] for t in checks[1:]):
        reasons.append("voltage modes")
    if not all(t["periodic"] and not t["beyond"] for t in checks[1:]):
        reasons.append("trace")
    if np.ptp(powers) > 50:
        reasons.append("spread")
    if min(powers) <= 30000 < max(powers):
        reasons.append("threshold")
    ok = r["valid"] and not reasons and r["gate"] != "unresolved"
    require(ok or r["gate"] == "unresolved", "disagreement")
    fast = q["fast_em_w"] - r["iron_w"] - r["mechanical_w"]
    close(fast - r["map_w"], powers[0] - r["field_w"], "debits")
    return row | {
        "valid": ok,
        "reason": ", ".join(reasons),
        "fast_shaft_w": fast,
        "field_shaft_w": powers[0],
        "delta_w": powers[0] - fast,
        "loop360_w": powers[1],
        "loop720_w": powers[2],
        "spread_w": r["spread_w"],
        "iron_w": r["iron_w"],
        "drag_w": r["mechanical_w"],
        "fit_exceeded": r["beyond_fit"],
        "adverse_w": min(powers) - r["iron_w"] * max(r["cut_edge_rel"]),
        "favorable_w": max(powers) - r["iron_w"] * min(r["cut_edge_rel"]),
        "peak_a": max(t["peak_a"] for t in checks),
        "phase_rms_a": max(max(t["rms_a"]) for t in checks),
        "j_a_mm2": max(t["max_j_a_mm2"] for t in checks),
        "device_est_a": max(t["device_a"] for t in checks),
        "loss_s": r["seconds_loss"],
    }


def run(path):
    verify_pools()
    ledger = read(CACHE / "ledger.json")
    finished = completed(ledger)
    rows = []
    screens = []
    inputs = {}
    work = []
    records = {r["id"]: r for r in table(DEST / "intervals.csv")}
    for r in ledger["receipts"]:
        if r["task"] != "r2.field" or r["status"] != "complete":
            continue
        folder = CACHE / r["label"]
        q = read(folder / "point.json")
        case = q["task"]
        require(case in finished, "missing")
        bind = read(WORK / q["key"] / "bind.json")
        require(
            bind["command"] == q["control"]
            and bind["key"] == q["key"] == q["data"]["cache"],
            "drift",
        )
        if case.startswith("f"):
            continue
        item = next(
            x
            for x in read(DEST / "requests.json")
            if x["variant"] == bind["motor"]["id"]
        )
        registered = records[item["id"]]
        stats = read(folder / "map.json")
        row = {
            k: registered[k]
            for k in (
                "id",
                "parent",
                "variant",
                "family",
                "terminal",
                "class",
                "top_m",
                "upper_wound_m",
                "top_active_kg",
                "variant_kg",
                "metal_kg",
                "end_kg",
                "shortened",
                "turns",
                "paths",
            )
        }
        close(float(row["variant_kg"]), bind["motor"]["kg"], "active mass")
        rows.append(
            row
            | {
                "task": case,
                "receipt": r["label"],
                "seconds": r["seconds"],
                "rpm": q["rpm"],
                "bus": 295,
                "key": q["key"],
                **stats,
                **measured(q),
            }
        )
        inputs[case] = {"point": q, "map": stats, "binding": bind}
        for a in q["work"]:
            work.append({"task": case, **a})
        if case.startswith("d"):
            for point in read(folder / "screens.json"):
                x = dict(point)
                cmd = x.pop("command", {})
                screens.append(
                    {
                        "task": case,
                        "variant": row["variant"],
                        **x,
                        **{k: cmd.get(k) for k in ("on_deg", "off_deg", "cap_a")},
                    }
                )
    write_records(path / "points.csv", rows)
    write_records(path / "fast.csv", screens)
    save(path / "energy.csv", work)
    write(path / "provenance.json", inputs)
    write_records(path / "diagnostics.csv", list(diagnostic()))
    summary = []
    for family in ("6/4", "12/8", "8/6"):
        for original in ("deferred", "budget cut", "screen reject"):
            matches = [
                r for r in rows if r["family"] == family and r["terminal"] == original
            ]
            summary.append(
                {
                    "family": family,
                    "original": original,
                    "attempted_parents": len({r["parent"] for r in matches}),
                    "paired_parents": len({r["parent"] for r in matches if r["valid"]}),
                    "paired_at_base": len(
                        {
                            r["parent"]
                            for r in matches
                            if r["valid"] and r["rpm"] == 6630
                        }
                    ),
                    "paired_at_receiving": len(
                        {
                            r["parent"]
                            for r in matches
                            if r["valid"] and r["rpm"] != 6630
                        }
                    ),
                }
            )
    save(path / "counts.csv", summary)
    from .figures import current

    current(path, rows)
    print(len(rows), Counter(r["gate"] for r in rows))


if __name__ == "__main__":
    run(batch())
