"""Generate design-only manifests. Only development coordinates reach the evaluator."""

import numpy as np

from .audit import g, p, preset
from .common import OUT, batch, digest, read, require, save, sha, table, write
from .registration import FAMILIES, PER_FAMILY, SEED


def manifest():
    n = sum(PER_FAMILY)
    parents = set()
    for family, child in zip(
        FAMILIES, np.random.SeedSequence(SEED).spawn(len(FAMILIES)), strict=True
    ):
        rng = np.random.default_rng(child)
        draws = rng.random((n, 8))
        for position, index in enumerate(rng.permutation(n)):
            u = draws[index].tolist()
            group = (
                0
                if position < PER_FAMILY[0]
                else 1
                if position < sum(PER_FAMILY[:2])
                else 2
            )
            parent = digest([family, u[0], *u[2:]])
            require(parent not in parents, "split collision")
            parents.add(parent)
            yield {
                "pool": ("development", "calibration", "audit")[group],
                "family": f"{family[0]}/{family[1]}",
                "index": int(index),
                "inclusion": PER_FAMILY[group] / n,
                "parent": parent,
                "id": digest([parent, u[1], "295-v1"]),
                **{f"u{i}": x for i, x in enumerate(u)},
            }


def label(row):
    require(row["pool"] == "development", "sealed")
    req, cfg = preset(295)
    ns, nr, ph = next(f for f in FAMILIES if f"{f[0]}/{f[1]}" == row["family"])
    u = np.array([row[f"u{i}"] for i in range(8)])
    hz = p.frequency_limit(nr, req)
    detail = {
        "id": row["id"],
        "family": row["family"],
        "frequency_margin_hz": hz.limit - hz.value,
        "geometry": None,
        "iron_margin_kg": None,
        "wound_margin_kg": None,
        "length_margin_m": None,
        "torque_margin_nm": None,
        "mmf_at": None,
        "status": "unsupported frequency" if hz.status == "fail" else "pending",
        "diagnostic": None,
    }
    try:
        m = g._machine(
            u, ns, nr, ph, 0.08, 0.20, req.max_speed_rpm, cfg.materials, 0.0001, 0.18
        ).model_copy(update={"coil_polarity": "alternating"})
        detail["geometry"] = digest(m.model_dump(mode="json"))
        g.require_valid(g.Design(machine=m, mesh=g.MeshSettings(preset="screening")))
        g.build_outline(m)
    except g.InputError as e:
        detail["diagnostic"] = str(e).splitlines()[0][:140]
        if hz.status != "fail":
            detail["status"] = "invalid geometry"
        return detail
    st = p.stage1(req, m, cfg.resolved_margin, cfg.j_peak, cfg.peak_cap)
    detail.update(
        iron_margin_kg=7 - st.mass.iron,
        wound_margin_kg=7 - st.mass.total,
        length_margin_m=0.18 - g.active_length(m),
        torque_margin_nm=st.torque_upper - cfg.resolved_margin * req.peak_torque_nm,
        mmf_at=st.mmf,
    )
    mechanical = [
        lim.name + " " + lim.status
        for lim in p.hard_limits(req, m)
        if lim.status != "pass"
    ]
    detail["diagnostic"] = st.reason or ", ".join(mechanical) or "deferred"
    if hz.status != "fail":
        detail["status"] = (
            "stage reject"
            if st.reason
            else "mechanical review"
            if mechanical
            else "pre-map survivor"
        )
    return detail


def targeted():
    outcomes = {(r["run"], r["id"]): r for r in table(OUT / "audit/outcomes.csv")}
    first = {}
    for r in table(OUT / "audit/rules.csv"):
        k = (r["run"], r["id"])
        if r["outcome"] == "fail":
            first.setdefault(k, r)
    for k, r in outcomes.items():
        reason = r["terminal"]
        gate = first.get(k, {})
        x = (
            abs(float(gate["margin"]) / float(gate["threshold"]))
            if gate.get("margin") and float(gate["threshold"]) > 0
            else None
        )
        if x is not None:
            reason = "near" if x <= 0.05 else "deep" if x > 0.2 else "intermediate"
        yield {
            "bus": k[0],
            "id": k[1],
            "family": r["family"],
            "parent": r["parent"],
            "rule": gate.get("rule"),
            "relative_miss": x,
            "stratum": reason,
        }


def run(path):
    rows = list(manifest())
    for pool in ("development", "calibration", "audit"):
        save(path / (pool + ".csv"), [r for r in rows if r["pool"] == pool])
    write(
        path / "seal.json",
        {
            "manifest": sha(path / "audit.csv"),
            "seed": SEED,
            "families": FAMILIES,
            "per_family": PER_FAMILY[-1],
            "duty": digest(read(OUT / "duty.json")),
            "plan": sha(OUT / "pairs/PLAN.md"),
        },
    )
    save(path / "targeted.csv", targeted())
    save(
        path / "diagnostics.csv", [label(r) for r in rows if r["pool"] == "development"]
    )
    print(len(rows), sha(path / "audit.csv"))


if __name__ == "__main__":
    run(batch())
