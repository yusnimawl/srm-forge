"""Publish the M01-r2 static evidence from saved records only."""

import argparse
import shutil
from pathlib import Path

import numpy as np

from .m01 import read, require, save, sha
from .r2.checks import assess, freeze
from .r2.diagnose import write
from .r2.run import PLAN, digest


def compare(result):
    rows = []
    for section in ("regression", "blind"):
        for item in result.get(section, []):
            p = item["prediction"]
            field = item["field"]
            rows.append(
                {
                    "group": section,
                    "state": item["label"],
                    "verdict": item["verdict"],
                    "angle_deg": p["tick"] * 60 / 208,
                    "center": p["center"],
                    **{f"amp_{k}": i for k, i in zip("ABCD", p["amps"], strict=True)},
                    **{f"error_mwb_turn_{k}": v * 1e3 for k, v in zip("ABCD", item["delta_wb"], strict=True)},
                    "max_mwb_turn": item["checks"]["flux_wb_turn"] * 1000,
                    "model_nm": p["nm"],
                    "fe_nm": field["nm"],
                    "delta_nm": item["delta_nm"],
                    "abs_delta_w": item["checks"]["torque_equivalent_w"],
                    **{
                        k: item[k]
                        for k in ("model_min_uh", "fe_min_uh", "model_active_min_uh", "fe_active_min_uh")
                    },
                }
            )
    return rows


def plot(dest, diag, rows, scales):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(1, 3, figsize=(14, 4.5), layout="constrained", width_ratios=[1, 1.55, 1])
    colors = ["#6d3668", "#14816b"]
    labels = ["r1 · 100 ns", "r1 · 50 ns", "r2 · both"]
    vals = [diag[k]["peak_a"][3] * 1e3 for k in ("pilot", "refine")] + [0]
    bars = ax[0].bar(labels, vals, color=[colors[0], colors[0], colors[1]], width=0.58)
    ax[0].bar_label(bars, fmt="%.2f", padding=2)
    ax[0].set(ylim=(0, 220), ylabel="Peak phase D current (mA)", title="Before excitation")
    y = np.arange(len(rows))
    for j, (key, limit, name) in enumerate(
        [("max_mwb_turn", 1, "Linkage"), ("abs_delta_w", 250, "Torque × speed")]
    ):
        ax[1].barh(
            y + (j - 0.5) * 0.34,
            [r[key] / limit * 100 for r in rows],
            height=0.32,
            label=name,
            color=colors[j],
        )
    ax[1].axvline(100, ls="--", color="#a4421a", lw=1.3)
    ax[1].set(
        yticks=y,
        yticklabels=[r["state"].replace("_", " ") for r in rows],
        title="Three earlier failures · local fits",
        xlabel="Percent of limit   ·   100% is the threshold",
    )
    ax[1].set_xlim(0, max(110, ax[1].get_xlim()[1]))
    ax[1].invert_yaxis()
    ax[1].legend(ncol=2, loc="lower left", bbox_to_anchor=(0, 1.085), frameon=False)
    bars = ax[2].bar(
        ["Lower current", "Higher current"],
        [r["scale_mj"] for r in scales[:2]],
        color=["#ac4420", colors[1]],
        width=0.48,
    )
    ax[2].bar_label(bars, fmt="%+.4f", padding=3)
    ax[2].axhline(0, color="black", lw=0.9)
    ax[2].set(title="Turn-on fit requires D > 0", ylabel="D = iᵀ(ψ − L i)   (mJ)", ylim=(-0.4, 1))
    fig.suptitle("M01-r2   /   Static validation stopped at the low-current fit", weight="bold")
    for a in ax:
        a.spines[["right", "top"]].set_visible(False)
    fig.savefig(dest / "checks.png", dpi=150)
    plt.close(fig)


def scale_row(f):
    i = np.array(f["amps"])
    h = np.array(f["h"])
    sec = i @ f["psi"]
    inc = i @ h @ i
    return {
        "label": f["label"],
        "tick": f["tick"],
        "i_psi_j": sec,
        "i_L_i_j": inc,
        "scale_mj": 1000 * (sec - inc),
        "fe_min_uh": np.linalg.eigvalsh(h)[0] * 1e6,
        "symmetry_h": abs(h - h.T).max(),
    }


def interrupted_fit(reg, fields, baseline):
    # The original evaluation stopped while building the predictions array.
    # Recover only the entries computed before the exception, with the same model.
    partial = {}
    for q in reg["known"] + reg["blind"]:
        try:
            partial.update(freeze(fields, [q]))
        except ValueError as exc:
            if str(exc) != "nonpositive saturation energy" or q["label"] != "turn_on":
                raise
            break
    else:
        raise ValueError("expected the documented stop")
    require(list(partial) == [q["label"] for q in reg["known"]], "unexpected partial fit")
    results = [assess(q["label"], partial[q["label"]], q, PLAN["limits"]) for q in reg["known"]]
    return {
        **baseline,
        "verdict": "miss",
        "stop": "nonpositive saturation energy at turn_on-0",
        "blind_verdict": "unresolved",
        "complete_freeze": False,
        "regression": results,
        "calibration": fields,
        "shaft_w": None,
        "component": "static magnetic approximation",
    }


def publish(root, dest):
    dest.mkdir(exist_ok=True, parents=True)
    baseline = read(root / "result.json")
    ledger = read(root / "ledger.json")
    reg = read(root / "registration.json")
    require(baseline["id"] == "M01-r2" and read(root / "identity.json")["plan"] == PLAN, "wrong study")
    require(
        baseline["key"] == digest([read(root / "identity.json"), sha(root / "registration.json")]),
        "state identity",
    )
    require("nonpositive saturation energy" in (root / "static.log").read_text(), "missing stop")
    fields = []
    for row, q in zip(ledger, reg["calibration"], strict=True):
        path = root / (q["label"] + ".json")
        require(
            row["complete"] and row["sha"] == sha(path) and row["key"] == digest([baseline["key"], q]),
            "changed field",
        )
        fields.append(read(path))
    result = interrupted_fit(reg, fields, baseline)
    for f in ["registration.json", "identity.json", "r1-diagnosis.json", "zero-r1.csv", "ledger.json"]:
        if (dest / f).exists():
            require(sha(root / f) == sha(dest / f), "published fixture differs")
        else:
            shutil.copyfile(root / f, dest / f)
    save(dest / "result.json", result)
    rows = compare(result)
    scales = [scale_row(f) for f in fields]
    write(dest / "calibration.csv", scales)
    write(dest / "checks.csv", rows)
    plot(dest, read(root / "r1-diagnosis.json"), rows, scales)
    print("states", len(ledger), "seconds", sum(t["seconds"] for t in ledger))
    for r in rows:
        print(
            r["state"], r["verdict"], r["max_mwb_turn"], r["abs_delta_w"], r["model_min_uh"], r["fe_min_uh"]
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--dest", required=True, type=Path)
    args = parser.parse_args()
    publish(args.root, args.dest)
