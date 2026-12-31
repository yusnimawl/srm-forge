"""Recheck the pilot, including the open-phase voltage error at extinction."""

import csv

import numpy as np

from ..r5.field import score
from ..r9.pilot import decision
from ..r16.model import state
from .event import event
from .plan import BASE, HERE, PLAN, digest, read, require, restore, sha, static_cases

DEST = BASE / "m01-r19"


def results():
    m = restore()
    require(sha(HERE / "plan.json") == read(DEST / "receipt.json")["plan"], "plan")
    for q, l, (label, t, x) in zip(
        PLAN["states"], read(DEST / "ledger.json"), static_cases(m), strict=True
    ):
        raw = DEST / (label + ".json")
        require(
            sha(raw) == l["raw"]
            and l["id"] == digest(q)
            and sha(DEST / (label + "-check.json")) == l["comparison"],
            "receipt",
        )
        require(q["label"] == label and q["tick"] == t, "identity")
        np.testing.assert_allclose(q["amps"], x, atol=1e-13)
        f = read(raw)
        c = score({**PLAN, "mesh": f["mesh"]["size"]}, q, f, f["mesh"])
        require(c["verdict"] == l["model"], "drift")
        for k, p in (
            ("prediction", m.state(t, x)),
            ("alternative", state(m, t, x, np.array(q["values"]), "current")),
        ):
            for v in ("nm", "psi", "joule", "h"):
                np.testing.assert_allclose(p[v], q[k][v], atol=1e-12)
            d = decision(q[k], q, c["physical"], label)
            err = np.array(d["delta_psi"])
            H = np.array(c["physical"]["h"])
            # Hold CD flux fixed in one local tangent step to estimate the
            # effect on B at the boundary. Ignore changes in earlier history.
            shift = np.linalg.solve(H[2:, 2:], err[2:])
            b = err[1] - H[1, 2:] @ shift
            yield {
                "id": label,
                "model": k,
                "verdict": d["verdict"],
                "tick": t,
                **dict(zip("ABCD", x, strict=True)),
                "max_mwb": 1000 * max(abs(err)),
                "error_w": d["checks"]["torque_equivalent_w"],
                "min_uh": d["checks"]["min_eigen_uh"],
                "b_model_minus_fe_mwb": 1000 * err[1],
                "b_fixed_cd_mwb": 1000 * b,
                "equivalent_ns_at_297v": 1e9 * b / 297,
            }


if __name__ == "__main__":
    for name, rows in (
        ("events", [event(n) for n in (200, 100, 50)]),
        ("checks", list(results())),
    ):
        with (DEST / f"{name}.csv").open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
            w.writeheader()
            w.writerows(rows)
        for r in rows:
            if name == "events":
                print(r["step_ns"], r["time_ns"])
            else:
                print(
                    r["id"],
                    r["model"],
                    r["verdict"],
                    round(r["max_mwb"], 4),
                    round(r["error_w"], 2),
                    round(r["equivalent_ns_at_297v"]),
                )
