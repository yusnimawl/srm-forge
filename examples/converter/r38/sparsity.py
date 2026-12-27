"""Measure interpolation headroom by omitting coarse samples on the same path."""

import csv

import numpy as np

from ..r20.path import Chart
from ..r31.rebuild import rows as earlier
from ..r37.rebuild import rows
from .transfer import DEST, OMEGA, probe


def omitted(fields, stride):
    # Retain the endpoints and every nth interior point. Test all omissions.
    samples = list(fields())
    keep = [j for j in range(len(samples)) if j % stride == 0 or j == len(samples) - 1]
    m = Chart(
        [
            {
                **r["physical"],
                "theta": r["theta"],
                "amps": r["amps"],
                "mixed": r["mixed"],
            }
            for j, (r, _) in enumerate(samples)
            if j in keep
        ]
    )
    bound = min(m.bound())
    for j, (r, _) in enumerate(samples):
        if j in keep:
            continue
        dist, flux, nm = probe(m, r["theta"], np.array(r["amps"]))
        a = r["physical"]
        mwb = max(abs(flux - a["psi"])) * 1000
        eq = abs(nm - a["nm"]) * OMEGA
        yield {
            "stride": stride,
            "end": r["end"],
            "retained": len(keep),
            "distance_a": dist,
            "mwb": mwb,
            "equivalent_w": eq,
            "min_uh": bound,
            "inside": dist <= 1.27,
            "pass_screen": bound > 1 and mwb <= 1 and eq <= 250,
        }


if __name__ == "__main__":
    data = []
    for k, fields in [(31, earlier), (37, rows)]:
        for stride in [2, 3]:
            group = list(omitted(fields, stride))
            data.extend({"source": k, **q} for q in group)
            print(
                k,
                stride,
                group[0]["retained"],
                len(group),
                sum(x["inside"] for x in group),
                sum(x["pass_screen"] for x in group),
                round(max(x["equivalent_w"] for x in group)),
            )
    with (DEST / "omitted.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=data[0], lineterminator="\n")
        w.writeheader()
        w.writerows(data)
