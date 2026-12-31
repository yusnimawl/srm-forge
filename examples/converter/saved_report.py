"""Display the M01-r3 receipt from archived arrays only."""

import csv
import math

import numpy as np

from .r3.model import OMEGA
from .r3.reproduce import BASE, read, require, sha

DEST = BASE / "m01-r3"


def write(path, rows):
    with path.open("w", newline="") as stream:
        w = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def bounds(segment):
    # The Hessian along the fitted segment has degree <= 5. Recover its
    # Bernstein coefficients from six stored matrices and check the other 59.
    rows = segment["path"]
    t = np.linspace(0, 1, len(rows))
    A = np.stack([math.comb(5, j) * t**j * (1 - t) ** (5 - j) for j in range(6)], axis=1)
    idx = [0, 13, 26, 38, 51, 64]
    h = np.array([s["h"] for s in rows]).reshape(len(rows), 16) * 1e6
    coeff = np.linalg.solve(A[idx], h[idx])
    residual = np.max(abs(h - A @ coeff))
    require(residual < 1e-6, "polynomial check failed")
    C = coeff.reshape(6, 4, 4)
    low = np.linalg.eigvalsh((C + C.transpose(0, 2, 1)) / 2).min()
    return {
        "pair": segment["name"],
        "min_full_uh": min(s["min_uh"] for s in rows),
        "min_conducting_uh": min(s["active_min_uh"] for s in rows),
        "min_secant_uh": min(s["secant_uh"] for s in rows[1:]),
        "bernstein_min_uh": low,
        "max_residual_uh": residual,
        "condition": np.linalg.cond(A[idx]),
    }


def tables():
    result = read(DEST / "result.json")
    baseline = read(DEST / "reproduction.json")
    require(sha(DEST / "freeze.json") == result["freeze"], "candidate drift")
    require(sha(DEST / "predictions.json") == result["prediction_sha256"], "prediction drift")
    errors = []
    for group in ("loaded", "calibration", "regression"):
        for s in result[group]:
            errors.append(
                {
                    "group": group,
                    "label": s["label"],
                    "tick": s["tick"],
                    **{f"{p}_mwb_turn": v * 1000 for p, v in zip("ABCD", s["delta_psi"], strict=True)},
                    "max_mwb_turn": max(abs(np.array(s["delta_psi"]))) * 1000,
                    "delta_nm": s["delta_nm"],
                    "abs_w": abs(s["delta_nm"]) * OMEGA,
                    "min_full_uh": s["min_uh"],
                    "min_conducting_uh": s["active_min_uh"],
                }
            )
    write(DEST / "errors.csv", errors)
    summaries = [bounds(s) for s in result["segments"]]
    write(DEST / "segments.csv", summaries)
    write(DEST / "limits.csv", [{"check": k, **v} for k, v in result["worst"].items()])
    rows = []
    for s in result["segments"]:
        name = s["name"]
        for key, b in s["boundaries"].items():
            for j, row in enumerate(b["sides"]):
                old = baseline[name].get("steps") if key == "mid" else None
                rows.append(
                    {
                        "pair": name,
                        "where": key,
                        "distance_a": row["step_a"],
                        "r2_work_uj": old[j]["work_uj"] if old else None,
                        **{k: v for k, v in row.items() if k not in ("left", "right", "step_a")},
                        **{
                            f"{side}_{k}": row[side][k]
                            for side in ("left", "right")
                            for k in ("joule", "nm", "min_uh", "active_min_uh")
                        },
                        **{
                            f"{side}_{p}_mwb_turn": 1000 * row[side]["psi"][k]
                            for side in ("left", "right")
                            for k, p in enumerate("ABCD")
                        },
                    }
                )
    write(DEST / "boundaries.csv", rows)
    return result, baseline, rows, summaries


def plot():
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import FormatStrFormatter

    _, baseline, rows, summaries = tables()
    fig, ax = plt.subplots(1, 3, figsize=(14, 4.2), layout="constrained")
    red, green = "#9f3819", "#06796a"
    old = baseline["critical"]["steps"]
    new = [r for r in rows if r["pair"] == "critical" and r["where"] == "mid"]
    for j, (side, k) in enumerate([("left", -1), ("right", 1)]):
        x = [59 + k * r["step_a"] for r in old]
        ax[0].plot(x, [r["linkages_mwb"][j][1] for r in old], "o-", color=red, label="r2" if j == 0 else None)
    pts = sorted(
        (59 + k * r["distance_a"], r[side + "_B_mwb_turn"])
        for r in new
        for side, k in [("left", -1), ("right", 1)]
    )
    ax[0].plot(*zip(*pts, strict=True), ".-", color=green, label="r3")
    ax[0].axvline(59, color="#777", ls=":", lw=0.8)
    ax[0].set(
        title="Phase B at tick 36",
        ylabel="Linkage (mWb·turn)",
        xlabel="Phase B current (A)",
        xticks=[58.9, 59, 59.1],
    )
    ax[0].xaxis.set_major_formatter(FormatStrFormatter("%.1f"))
    ax[0].legend(frameon=False)
    centers = [r for r in rows if r["where"] == "mid" and r["distance_a"] == 0.01]
    names = ["Turn-on", "Overlap", "Extinction", "Critical"]
    y = np.arange(4)
    for j, (key, label, c) in enumerate([("r2_work_uj", "r2", red), ("work_uj", "r3", green)]):
        ax[1].barh(y + (j - 0.5) * 0.32, [r[key] or 0 for r in centers], height=0.32, label=label, color=c)
    ax[1].axvline(0, color="#555", lw=0.7)
    ax[1].text(-0.08, -0.12, "r2 fit failed", ha="right", va="center", fontsize=9, color=red)
    ax[1].set(
        title="Midpoint test at ±0.01 A",
        xlabel="Δi · Δψ (µJ)",
        yticks=y,
        yticklabels=names,
        xlim=(-2.45, 0.6),
    )
    ax[1].invert_yaxis()
    bars = ax[2].barh(y, [r["bernstein_min_uh"] for r in summaries], height=0.52, color=green)
    ax[2].bar_label(bars, fmt="%.1f", padding=3)
    ax[2].set(
        title="Lower bound along each segment",
        xlabel="Smallest incremental eigenvalue (µH)",
        yticks=y,
        yticklabels=names,
        xlim=(0, 660),
    )
    ax[2].invert_yaxis()
    for a in ax:
        a.spines[["right", "top"]].set_visible(False)
    fig.suptitle("M01-r3   /   Saved-data checks • Independent field validation pending", weight="bold")
    fig.savefig(DEST / "continuity.png", dpi=145)
    plt.close(fig)


if __name__ == "__main__":
    plot()
