"""Independent score reconstruction with the frozen limits."""

import csv

import numpy as np

from .study import BASE, ORDER, cases, decision, interpolate, read

DEST = BASE / "m01-r11"


def results():
    jets = read(DEST / "jets.json")
    for method in ("Hermite", "Wide", "Enriched"):
        data = read(DEST / (method + ".json"))
        for name, q, r in cases():
            if name in (
                ORDER["basis"] if method == "Enriched" else ORDER["basis"][:-1]
            ):
                continue
            x = data[name]
            p = x["prediction"]
            if method == "Hermite":
                t = q["tick"]
                a, b = ("lower", "upper") if t <= 36.5 else ("upper", "four")
                z = interpolate(jets[a], jets[b], t, np.array(q["amps"]))
                for k in z:
                    np.testing.assert_allclose(z[k], p[k], atol=1e-12)
            c = decision(p, q, r, name)
            if c["verdict"] != x["verdict"]:
                raise ValueError("decision mismatch")
            yield {
                "method": method,
                "state": name,
                "verdict": c["verdict"],
                "max_mwb": 1000 * c["checks"]["flux_wb_turn"],
                "error_w": c["checks"]["torque_equivalent_w"],
                "min_uh": c["checks"]["min_eigen_uh"],
                "seconds": x["seconds"],
            }


if __name__ == "__main__":
    rows = list(results())
    with (DEST / "scores.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    for method in ("Hermite", "Wide", "Enriched"):
        group = [x for x in rows if x["method"] == method]
        print(method, len(group), np.median([x["seconds"] for x in group]))
        print(
            [
                (x["state"], round(x["max_mwb"], 4), round(x["error_w"], 2))
                for x in group
                if x["verdict"] != "pass"
            ]
        )
