"""Rebuild numerical checks from the two original and revised evidence sets. No FE."""

from math import pi

import numpy as np

from ..common import (
    CACHE,
    OUT,
    D,
    batch,
    digest,
    read,
    require,
    save,
    sha,
    table,
    write,
)
from ..profile import source, verify
from ..reduce import close, power_balance
from ..registration import NOMINAL
from .cost import DEST, WORK
from .register import verify_pools
from .series import completed


def verify_work(path, r, motor, control):
    n = r["count"]
    pitch = 2 * pi / motor["rotor"]
    with np.load(path / "field.npz") as raw:
        require(
            np.allclose(raw["angles"], np.arange(n) * pitch / n, atol=1e-12, rtol=0),
            "angle",
        )
        require(
            raw["currents"].shape == (n, motor["phases"])
            and all(np.isfinite(raw[k]).all() for k in raw.files),
            "raw",
        )
        if not r["settled"]:
            return []
        close(
            float(raw["torque"].mean()) * r["rpm"] * pi / 30,
            r["field_w"],
            "field torque",
        )
        close(float(np.max(abs(raw["currents"]))), r["sampled"]["peak_a"], "sampled")
    require(
        0 <= r["change"] < 0.005 and 0 <= r["residual"] < 0.01 and r["strength"] == 1,
        "convergence",
    )
    flows = []
    with np.load(path / "dense.npz") as dense:
        for i, n in enumerate((360, 720), 1):
            values = power_balance(
                dense, n, r["rpm"] * motor["rotor"] / 60, motor["resistance"]
            )
            trace = r["steps" + str(n)]
            close(values["closed_w"], trace["loop_w"], "work")
            close(
                values["closed_w"] - r["iron_w"] - r["mechanical_w"],
                r["shaft_w"][i],
                "debit",
            )
            close(values["max_rms_a"], max(trace["rms_a"]), "rms")
            close(values["peak_a"], trace["peak_a"], "peak")
            require(
                values["peak_a"] <= control["cap_a"] + 1e-7
                and trace["device_a"] <= 170
                and trace["modes_ok"]
                and trace["periodic"]
                and not trace["beyond"]
                and values["max_voltage_v"] <= r["bus"] + 1e-5,
                "trace",
            )
            if r["valid"]:
                require(trace["max_j_a_mm2"] <= 20 and trace["valid"], "dense current")
            flows.append(values)
    return flows


def row(r, stator, rotor, band):
    require(r["valid"] and r["gate"] == "above" and r["spread_w"] <= 50, "comparison")
    return {
        "key": r["cache"],
        "band": band,
        "stations": r["count"],
        "increments": band // (6 * r["count"]),
        "stator_triangles": stator,
        "rotor_triangles": rotor,
        "command": digest(r["control"]),
        "fast_em_w": r["map_w"],
        "field_em_w": r["field_w"],
        "shaft_w": r["shaft_w"][0],
        "loop360_w": r["shaft_w"][1],
        "loop720_w": r["shaft_w"][2],
        "iron_w": r["iron_w"],
        "drag_w": r["mechanical_w"],
        "fit_exceeded": r["beyond_fit"],
        "adverse_w": min(r["shaft_w"]) - max(r["cut_edge_rel"]) * r["iron_w"],
        "favorable_w": max(r["shaft_w"]) - min(r["cut_edge_rel"]) * r["iron_w"],
        "spread_w": r["spread_w"],
        "peak_a": r["steps720"]["peak_a"],
        "device_est_a": r["steps720"]["device_a"],
        "rms_a": max(r["steps720"]["rms_a"]),
        "j": r["steps720"]["max_j_a_mm2"],
        "passes": r["passes"],
        "change": r["change"],
        "residual": r["residual"],
    }


def run(path):
    verify_pools()
    ledger = read(CACHE / "ledger.json")
    require(len(completed(ledger)) == 12, "missing work")
    motors, _, _ = verify()
    from srmcore.model.design import Design

    from .solve import identify

    orig = next(
        r
        for r in table(D / "coupled.csv")
        if r["id"] == "F-7.0" and float(r["rpm"]) == NOMINAL and r["bus"] == "295"
    )
    folder = source(orig)
    archive = read(folder / "result.json")
    data = {}
    rows = []
    energy = [
        {"task": "original", **x}
        for x in verify_work(folder, archive, motors["F-7.0"], archive["control"])
    ]
    decisions = []
    for receipt in ledger["receipts"]:
        if receipt["task"] != "r2.field" or receipt["status"] != "complete":
            continue
        src = CACHE / receipt["label"]
        q = read(src / "point.json")
        tag = q["task"]
        root = WORK / q["key"]
        bind = read(root / "bind.json")
        motor = bind["motor"]
        ref = Design.model_validate(bind["ref"])
        r = q["data"]
        actual = identify(motor, ref, q["control"], r["count"], 295, r["rpm"])
        require(
            q["key"] == r["cache"] == bind["key"] == actual
            and r["control"] == q["control"],
            "identity",
        )
        flows = verify_work(root, r, motor, q["control"])
        energy.extend({"task": tag, **x} for x in flows)
        if not tag.startswith("f"):
            stats = read(src / "map.json")
            from srmapp.evaluate import cached_raw_map
            from srmcore.maps.identity import design_hash

            item = next(
                x for x in read(DEST / "requests.json") if x["variant"] == motor["id"]
            )
            d = Design.model_validate(item["design"])
            # The map precedes Model.design(mm). Require both exact representations.
            mapped = d.model_copy(
                update={"machine": d.machine.model_copy(update={"turns_per_pole": 20})}
            )
            expected_mm = d.machine.stack_length * 1000
            field_machine = mapped.machine.model_copy(
                update={"stack_length": expected_mm / 1000}
            )
            require(
                motor["mm"] == expected_mm
                and design_hash(d) == motor["design"]
                and mapped.model_copy(update={"machine": field_machine}) == ref,
                "geometry",
            )
            raw = cached_raw_map(mapped, stats["top_a"], cache_dir=WORK / "maps")
            require(
                raw is not None
                and raw.complete
                and not raw.filled.any()
                and raw.design_hash == design_hash(mapped) == stats["ref"],
                "map readback " + tag,
            )
            close(r["kg"], motor["kg"], "active mass")
            decisions.append(
                {
                    "task": tag,
                    "id": item["id"],
                    "case": q["key"],
                    "map": stats["ref"],
                    "field_ref": design_hash(ref),
                    "mm_roundtrip_delta_m": field_machine.stack_length
                    - mapped.machine.stack_length,
                    "parent": item["parent"],
                    "variant": item["variant"],
                    "winding": digest(item["winding"]),
                    "point_sha": sha(src / "point.json"),
                    "verified_work": bool(flows),
                    "valid": r["valid"],
                }
            )
            continue
        pre = read(src / "band.json")
        require(
            motor == motors["F-7.0"]
            and archive["control"] == q["control"]
            and pre["source"] == orig["cache"],
            "matched F",
        )
        old = Design.model_validate(pre["old_ref"])
        require(
            old.machine == ref.machine
            and old.mesh.model_copy(update={"airgap_circumferential_divisions": 3120})
            == ref.mesh,
            "mesh drift",
        )
        if tag == "f52":
            rows.append(
                row(archive, pre["stator_triangles"], pre["rotor_triangles"], 1560)
            )
        rows.append(row(r, r["stator_triangles"], r["rotor_triangles"], 3120))
        data[tag] = {
            "receipt": receipt["label"],
            "seconds": receipt["seconds"],
            "identity": bind,
            "preflight": pre,
            "evidence": q,
        }
    require(
        [r["stations"] for r in rows] == [52, 52, 104]
        and len({r["key"] for r in rows}) == 3,
        "distinct resolutions",
    )
    h = next(
        r
        for r in table(OUT / "pairs/points.csv")
        if r["id"] == "H-7.0" and r["rank"] == "1"
    )
    gap = rows[0]["shaft_w"] - float(h["field_shaft_w"])
    for i, r in enumerate(rows):
        r["change_w"] = r["shaft_w"] - rows[max(0, i - 1)]["shaft_w"]
        r["share_of_gap_pct"] = 100 * r["change_w"] / gap
        r["gap_to_H_w"] = r["shaft_w"] - float(h["field_shaft_w"])
        r["cut_clearance_w"] = r["adverse_w"] - float(h["max_cut_w"])
    save(path / "sensitivity.csv", rows)
    save(path / "verification.csv", decisions)
    save(path / "work.csv", energy)
    write(path / "sources.json", data)
    print(
        [
            (
                round(r["change_w"], 3),
                round(r["gap_to_H_w"], 3),
                round(r["cut_clearance_w"], 3),
            )
            for r in rows
        ]
    )


if __name__ == "__main__":
    run(batch())
