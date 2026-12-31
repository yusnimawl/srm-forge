"""Reconcile saved fields and dense traces independently of the coupled audit."""

import math

import numpy as np

from .analysis import csvfile
from .gears import Road, elapsed, table
from .models import OUT, read


def verify():
    m = {r["id"]: r for r in read(OUT / "motors.json") if "id" in r}
    cases = []
    for f in sorted(OUT.glob("coupled/*/result.json")):
        r = read(f)
        if not r["settled"]:
            continue
        motor = m[r["id"]]
        with np.load(f.parent / "field.npz") as field:
            angular = r["rpm"] * 2 * math.pi / 60
            field_w = math.fsum(field["torque"]) / len(field["torque"]) * angular
            drag = r["mechanical_w"] + sum(r["regions_w"].values())
            assert math.isclose(field_w - drag, r["shaft_w"][0], abs_tol=0.0001)
            split = abs(field["torque"][::2].mean() - field["torque"].mean()) * angular
        assert math.isclose(r["input_w"] - r["total_loss_w"], r["shaft_w"][0], abs_tol=0.0001)
        with np.load(f.parent / "dense.npz") as d:
            for j, n in enumerate((360, 720), 1):
                i = d[f"amps_{n}"]
                volts = d[f"applied_v_{n}"]
                psi = d[f"psi_{n}"]
                end = d[f"end_psi_{n}"]
                dt = 60 / (r["rpm"] * motor["rotor"] * n)
                delta = dt * (volts - i * motor["resistance"])
                assert np.allclose(np.diff(np.vstack([psi, end]), axis=0), delta, atol=1e-10, rtol=0)
                assert i.shape == (n, motor["phases"])
                rms = np.sqrt((i**2).mean(axis=0))
                dc = motor["resistance"] * (rms**2).sum()
                info = r[f"steps{n}"]
                assert math.isclose(dc, info["dc_w"], abs_tol=1e-6)
                if r["valid"]:
                    assert abs(volts).max() <= r["bus"] + 1e-5 and info["periodic"]
                    assert rms.max() / (motor["area_mm2"] * motor["paths"]) <= 20
                    assert info["device_a"] <= 170
                # The terminal current of a periodic trace can differ by the closure tolerance.
                work = (delta * 0.5 * (i + np.roll(i, -1, axis=0))).sum()
                loop = work / (dt * n)
                error = loop - drag - r["shaft_w"][j]
                assert abs(error) < 1, (f, error)
                cases.append(
                    {
                        "id": r["id"],
                        "bus": r["bus"],
                        "rpm": r["rpm"],
                        "samples": r["count"],
                        "steps": n,
                        "valid": r["valid"],
                        "field_w": field_w,
                        "half_grid_delta_w": split,
                        "loop_recheck_error_w": error,
                        "max_abs_v": abs(volts).max(),
                        "rms_j": rms.max() / (motor["area_mm2"] * motor["paths"]),
                        "dc_w": dc,
                    }
                )
    csvfile("verification", cases)
    curves = read(OUT / "fine-curves.json")
    for r in read(OUT / "fine-gears.json"):
        if r["label"] != "refined" or r["method"] != "all":
            continue
        data = next(c for c in curves if c[0]["bus"] == r["bus"])
        assert r["rpm150"] < 20000 and all(s["pre_rpm"] < 20000 for s in r["changes"])
        assert math.isclose(
            elapsed(table(data, Road()), r["ratios"], r["shifts"], Road(), 50, 150), r["t50_150"]
        )
    print(
        len(cases) // 2,
        "coupled records rechecked. Largest flux-loop arithmetic difference (W)",
        max(abs(c["loop_recheck_error_w"]) for c in cases),
    )


if __name__ == "__main__":
    verify()
