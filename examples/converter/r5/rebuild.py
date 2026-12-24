"""Reproduce r5 comparisons and energy quadrature from saved points only."""

import csv

import numpy as np

from .field import score
from .plan import BASE, HERE, STEP, digest, read, require, sha

DEST = BASE / "m01-r5"


def rows():
    plan = read(HERE / "plan.json")
    require(
        sha(HERE / "plan.json") == read(DEST / "receipt.json")["plan"], "registration"
    )
    for name, expected in plan["inputs"].items():
        require(sha(BASE / name) == expected, "inputs")
    meshes = read(DEST / "mesh.json")
    for q, record in zip(plan["states"], read(DEST / "ledger.json"), strict=True):
        label = q["label"]
        raw = DEST / (label + ".json")
        dst = DEST / (label + "-check.json")
        require(
            digest(q) == record["id"]
            and sha(raw) == record["raw"]
            and sha(dst) == record["comparison"],
            label,
        )
        r = read(raw)
        c = score(plan, q, r, meshes[label])
        ref = read(dst)
        require(c["verdict"] == ref["verdict"] == record["model"], "decision")
        for k in ("delta_j", "delta_nm", "delta_psi", "delta_h", "identity_j"):
            np.testing.assert_allclose(c[k], ref[k], atol=1e-14)
        p = q["prediction"]
        f = c["physical"]
        yield {
            "vector": label[:2],
            "tick": q["tick"],
            "r3": c["verdict"],
            "model_j": p["joule"],
            "fe_j": f["coenergy"],
            "end_j": f["end_j"],
            "bias_j": c["delta_j"],
            "model_nm": p["nm"],
            "arkkio_nm": f["nm"],
            "virtual_nm": f["vw"],
            "signed_error_w": c["delta_nm"] * 18961.8 * np.pi / 30,
            **{
                f"delta_{k}_mwb_turn": v * 1000
                for k, v in zip("ABCD", c["delta_psi"], strict=True)
            },
            "max_abs_delta_h_uh": c["max_delta_uh"],
            **{
                f"{s}_{k}": c[s][k]
                for s in ("model", "fe")
                for k in ("min_uh", "active_uh", "symmetry_h")
            },
            "identity_j": c["identity_j"][1],
            "residual": r["residual"],
            "seconds": record["end_s"] - record["start_s"],
        }


def intervals(data):
    for name in ("I1", "I2"):
        group = sorted(
            [r for r in data if r["vector"] == name], key=lambda r: r["tick"]
        )
        a, m, b = group
        require(a["end_j"] == m["end_j"] == b["end_j"], "end energy drift")
        out = {"vector": name}
        for k in ("model", "fe", "bias"):
            d = b[k + "_j"] - a[k + "_j"]
            out[k + "_delta_j"] = d
            out[k + "_mean_nm"] = d / STEP
        for key in ("arkkio_nm", "virtual_nm"):
            out["trap_" + key] = (a[key] + b[key]) / 2
            out["simpson_" + key] = (a[key] + 4 * m[key] + b[key]) / 6
        out["first_half_nm"] = 2 * (m["fe_j"] - a["fe_j"]) / STEP
        out["second_half_nm"] = 2 * (b["fe_j"] - m["fe_j"]) / STEP
        yield out


def save(name, data):
    with (DEST / name).open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=data[0], lineterminator="\n")
        w.writeheader()
        w.writerows(data)


if __name__ == "__main__":
    points = list(rows())
    save("points.csv", points)
    save("intervals.csv", list(intervals(points)))


def plot(points):
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(1, 3, figsize=(12, 4.1), layout="constrained")
    fig.suptitle(
        "M01-r5    /    Same currents at three rotor positions",
        fontsize=16,
        weight="bold",
    )
    for label, col, mark in [("I1", "#087556", "o"), ("I2", "#b62e48", "s")]:
        group = sorted(
            [r for r in points if r["vector"] == label], key=lambda r: r["tick"]
        )
        for ax, key, title in zip(
            axes,
            ["model_nm", "arkkio_nm", "bias_j"],
            ["Frozen torque  ·  N·m", "FE torque  ·  N·m", "Model − FE coenergy  ·  J"],
            strict=True,
        ):
            ax.plot(
                [r["tick"] for r in group],
                [r[key] for r in group],
                color=col,
                marker=mark,
                lw=1.6,
                ms=7,
                label=label,
                ls="--" if label == "I2" else "-",
            )
            ax.set_title(title, loc="left", fontsize=12)
            ax.set_xticks([35, 35.5, 36])
            ax.set_xlabel("Mechanical tick")
            ax.spines[["top", "right"]].set_visible(False)
            ax.grid(axis="y", alpha=0.2)
    axes[0].legend(frameon=False)
    fig.savefig(DEST / "matched.png", dpi=150)
    plt.close(fig)


if __name__ == "__main__":
    plot(points)
