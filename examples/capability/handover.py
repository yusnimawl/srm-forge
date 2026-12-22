"""Find shifts that reach a previously tested receiving rpm. This is a speed constraint only."""

import math

import numpy as np

from .analysis import csvfile, flatten
from .gears import RAT, SETS, SH, K, Road, describe, table
from .models import BUSES, OUT, read


def shift_set(curves, floor, ceiling):
    road = Road(ceiling=ceiling)
    tables = [table(d, road) for d in curves]
    # Same physical ratios and speed on all buses; enforce coastdown on the upshift.
    a, b = SETS[2].T
    mask = RAT[b, None] * K * road.coast(SH) >= floor
    costs = []
    with np.errstate(invalid="ignore"):
        for start, end, tr, _ in tables:
            t = end[b, None] - start[a, None] + tr[a, b]
            costs.append(np.where(mask & np.isfinite(t), t, np.inf))
    score = np.max(costs, axis=0)
    i, j = np.unravel_index(np.argmin(score), score.shape)
    if not math.isfinite(score[i, j]):
        return []
    ratios = RAT[SETS[2][i]].tolist()
    return [
        dict(describe(d, tab, ratios, [int(SH[j])], road), min_receiving_rpm=floor, ceiling=ceiling)
        for d, tab in zip(curves, tables, strict=True)
    ]


def run():
    curves = read(OUT / "fine-curves.json")
    if [d[0]["bus"] for d in curves] != list(BUSES):
        raise ValueError("missing bus")
    rows = []
    for top in (20000, 19000):
        for floor in (0, 14000, 14851.2):
            rows.extend(shift_set(curves, floor, top))
    csvfile("handover", flatten(rows))
    for row in rows:
        if row["bus"] == 295:
            print(
                row["ceiling"],
                row["min_receiving_rpm"],
                row["ratios"],
                row["shifts"],
                *[round(row[k], 3) for k in ("t50_90", "t50_150", "v10", "force50_n")],
                {k: round(v, 1) for k, v in row["changes"][0].items()},
            )


if __name__ == "__main__":
    run()
