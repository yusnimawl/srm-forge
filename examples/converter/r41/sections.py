"""Relax angular sections independently. Bound separation without sampling the interior."""

import csv

import numpy as np

from .coverage import DEST, OMEGA, PERIOD, PITCH_NS, build, chart, check, require


def separation(m, n):
    # The difference of the current centers is cubic on every shared span.
    # Project the four Bernstein coefficients along the midpoint vector.
    start = 825000e-9 * OMEGA
    end = start + np.pi / 3
    knots = np.unique(np.r_[m.x + np.pi / 3, n.x, start, end])
    knots = knots[(knots >= start) & (knots <= end)]

    def delta(x, k=0):
        return n.u(x, k) - m.u(x - np.pi / 3, k)

    a, b = knots[:-1], knots[1:]
    v = delta((a + b) / 2)
    v /= np.linalg.norm(v, axis=1)[:, None]
    h = (b - a)[:, None] / 3
    ctrl = [delta(a), delta(a) + h * delta(a, 1), delta(b) - h * delta(b, 1), delta(b)]
    return min(np.sum(q * v, axis=1).min() for q in ctrl)


def pair(m, n, offset, j, start, span):
    left = check(m, start, offset, j, span, 1)
    right = check(n, start, offset, j, span, 0)
    return {
        "offset": offset / PERIOD,
        "shift_pitches": j,
        "start_ns": start,
        "span_ns": span,
        "first_gap_mwb": left["gap_mwb"],
        "second_gap_mwb": right["gap_mwb"],
        "both_excluded": left["excluded"] and right["excluded"],
    }


if __name__ == "__main__":
    m, n = build()[0], chart()
    d = separation(m, n)
    print("separation A", d)
    require(d > 2 * 1.27, "disjoint")
    all_rows = []
    for width in (PITCH_NS, 50000, 20000):
        rows = [
            pair(m, n, o, j, 825000 + s, min(width, PITCH_NS - s))
            for o in range(0, PERIOD, PERIOD // 4)
            for j in range(3, 67)
            for s in np.arange(0, PITCH_NS - 0.01, width)
        ]
        excluded = [q for q in rows if q["both_excluded"]]
        print(
            width,
            len(rows),
            len(excluded),
            sum(q["span_ns"] for q in excluded) / PITCH_NS / 256,
        )
        all_rows.extend([{**r, "partition_ns": width} for r in rows])
    with (DEST / "sections.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=all_rows[0], lineterminator="\n")
        w.writeheader()
        w.writerows(all_rows)
