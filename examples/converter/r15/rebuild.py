"""Auditable table of the fresh static checks. No simulation."""

import csv

import numpy as np

from ..r5.field import score
from .plan import restore
from .run import BASE, HERE, PLAN, digest, read, require, sha

DEST = BASE / "m01-r15"


def rows():
    model = restore()
    require(sha(HERE / "plan.json") == read(DEST / "receipt.json")["plan"], "plan")
    for q, l in zip(PLAN["states"], read(DEST / "ledger.json"), strict=True):
        path = DEST / (q["label"] + ".json")
        require(
            l["id"] == digest(q)
            and sha(path) == l["raw"]
            and sha(DEST / (q["label"] + "-check.json")) == l["comparison"],
            "ledger",
        )
        r = read(path)
        p = model.state(q["tick"], np.array(q["amps"]))
        for k, v in p.items():
            np.testing.assert_allclose(v, q["prediction"][k], atol=1e-13)
        c = score({**PLAN, "mesh": r["mesh"]["size"]}, q, r, r["mesh"])
        require(c["verdict"] == l["model"], "decision drift")

        yield {
            "state": q["label"],
            "tick": q["tick"],
            "status": c["verdict"],
            **dict(zip("ABCD", q["amps"], strict=True)),
            "max_mwb": 1000 * c["checks"]["flux_wb_turn"],
            "error_w": c["checks"]["torque_equivalent_w"],
            "min_uh": c["checks"]["min_eigen_uh"],
            "max_abs_delta_uh": c["max_delta_uh"],
            "pred_nm": p["nm"],
            "fe_nm": c["physical"]["nm"],
        }


def audit(m):
    from ..r12.rebuild import bounds
    from .patch import STEP

    info = {"min_uh": min(a["min_uh"] for a in bounds(m))}
    require(info["min_uh"] > 1, "tangent")
    for ns in (100, 50):
        dt = ns * 1e-9
        n = read(BASE / "m01-r14/receipt.json")["off"][str(ns)]["steps"]
        require(n == np.ceil(1 / (1896.18 * dt)), "pitch")
        x = np.arange(n + 1) * dt * 1896.18 * 208 * STEP
        H = m.curve(x)
        i = np.zeros((len(x), 4))
        psi = np.einsum("nij,nj->ni", H, i)
        torque = np.einsum("nij,ni,nj->n", m.curve(x, 1), i, i) / 2
        # At zero, a positive candidate would turn on a diode. Check the
        # inactive-set inequality at every endpoint against the r14 off path.
        residual = np.diff(psi, axis=0) + 297 * dt
        require(np.all(residual > 0) and not psi.any() and not torque.any(), "off")
        info[str(ns)] = {
            "steps": n,
            "min_blocked_residual_wb": residual.min().item(),
            "max_abs_flux_wb": float(abs(psi).max()),
            "max_abs_nm": float(abs(torque).max()),
        }
    return info


if __name__ == "__main__":
    import json

    out = audit(restore())
    (DEST / "off.json").write_text(json.dumps(out, indent=2) + "\n")
    print(out)
    data = list(rows())
    with (DEST / "reach.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=data[0], lineterminator="\n")
        w.writeheader()
        w.writerows(data)
    for x in data:
        print(x["state"], x["status"], round(x["max_mwb"], 5), round(x["error_w"], 2))

    import matplotlib.pyplot as plt

    age = [r for r in data if r["state"].startswith("age")]
    x = [float(r["state"][4:]) for r in age]
    fig, (a, b) = plt.subplots(1, 2, figsize=(9, 3.7), layout="constrained")
    for ax, key, limit, label in [
        (a, "max_mwb", 1, "Largest linkage error (mWb·turn)"),
        (b, "error_w", 250, "Torque error × speed (W)"),
    ]:
        ax.axhline(limit, ls="--", color="#aa3d39", label="Limit")
        ax.plot(
            x, [r[key] for r in age], marker="o", color="#126252", label="Static probes"
        )
        ax.set(
            xlabel="Nominal conduction age (µs)", ylabel=label, ylim=(0, limit * 1.12)
        )
        ax.grid(alpha=0.2)
    b.legend(loc="upper left")
    fig.savefig(DEST / "reach.png", dpi=165)
