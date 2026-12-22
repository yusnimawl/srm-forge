"""Local runner tests. Archive integration needs the private LattePanda caches."""

import csv
from pathlib import Path

import numpy as np
import pytest

from examples.capability.coupled import at_point, audit, verdict
from examples.capability.gears import (
    RAT,
    SETS,
    K,
    R,
    Road,
    at_ten,
    elapsed,
    force,
    interpolate,
    options,
    table,
)
from examples.capability.models import ARCH, OUT, load_models, read
from examples.capability.screen import cache_id, omega, point, tables
from examples.drive_lab.gate_check import balance


def curve():
    return [{"rpm": x, "shaft_nm": 40, "id": "mock", "bus": 300} for x in range(0, 20001, 500)]


def test_units_and_power():
    road = Road()
    assert 50 * K * 12 == pytest.approx(5304)
    assert R == pytest.approx(0.3000658806)
    assert 30000 / omega(10342.8) == pytest.approx(27.698389)
    assert force(curve(), 12, 50, road) * 50 / 3.6 == pytest.approx(40 * omega(5304) * 0.93)
    assert road.kw(120) == pytest.approx(14.724, abs=0.001)
    assert road.kw(150) == pytest.approx(27.646, abs=0.001)
    x = balance([34900, 34890, 34910], 240, 30, 2900)
    assert x["shaft_w"][0] == 34630
    assert x["input_w"] == x["shaft_w"][0] + x["total_loss_w"]


def test_invalid_and_hardware_identity():
    rows = curve()
    del rows[4]["shaft_nm"]
    assert np.isnan(interpolate(rows, [1800, 2000, 2100, 20000, 20010, -1])).all()
    assert np.isfinite(interpolate(rows, [1500, 2500, 19999])).all()
    rows[1]["id"] = "changed"
    with pytest.raises(ValueError):
        interpolate(rows, 1000)


@pytest.mark.parametrize(
    "powers,expected",
    [
        ([30000] * 3, "miss"),
        ([29999, 30001, 30002], "unresolved"),
        ([35400, 35451, 35400], "unresolved"),
        ([32111, 32112, 32114], "above"),
    ],
)
def test_strict_gate(powers, expected):
    assert verdict(powers, True) == expected
    assert verdict(powers, False) == "unresolved"


def test_cache_key():
    assert (
        len(
            {
                cache_id({"id": m}, b, r, g)
                for m in ["H", "F"]
                for b in [295, 300, 355]
                for r in [5304, 15912]
                for g in [(180, 28), (360, 80)]
            }
        )
        == 24
    )


def test_shift():
    road = Road()
    tab = table(curve(), road)
    delayed = elapsed(tab, [21, 14], [90], road, 50, 150)
    immediate = elapsed(tab, [21, 14], [90], Road(shift=0), 50, 150)
    assert delayed > immediate + 0.25 and road.coast(90) < 90
    assert elapsed(tab, [21], [], road, 50, 150) is None
    assert 90 < at_ten(tab, [21, 14], [90], road) <= 150
    for n in [1, 2, 3]:
        scores, shifts = options(tab, n)
        j = np.argmin(scores)
        assert elapsed(tab, RAT[SETS[n][j]].tolist(), [a[j] for a in shifts], road, 50, 150) == pytest.approx(
            scores[j]
        )


@pytest.mark.skipif(
    not (ARCH / "attempt-01").exists() or not (OUT / "motors.json").is_file(),
    reason="runner archives and study inputs required",
)
def test_archive_replay_and_unbounded_search(tmp_path):
    import shutil

    models = load_models()
    for idx, (k, target) in enumerate([("O", 18117.019), ("F", 17916.125)], 1):
        source = ARCH / f"attempt-{idx:02}"
        folder = tmp_path / k
        folder.mkdir()
        for file in ["field.npz", "field.json", "loss.json"]:
            shutil.copyfile(source / file, folder / file)
        from examples.capability.models import save

        field = read(folder / "field.json")
        save(folder / "field.json", dict(field, bus=field["bus_v"]))
        m = next(x for x in read(OUT / "motors.json") if x.get("id") == k + "-original")
        model = at_point(models[k], m, 300, 5304)
        replay = audit(model, folder)
        assert replay["valid"] and replay["shaft_w"][0] == pytest.approx(target, abs=0.001)
        assert replay["shaft_w"] == pytest.approx(read(source / "audit.json")["shaft_w"])
        pre = tables(models[k], m, (180, 28), [1])
        assert point(models[k], m, 355, 15912, pre)["shaft_w"] > 40000
        with pytest.raises(ValueError):
            at_point(models[k], m, 295, 20000)
        for rpm in [5304, 9282, 18564]:
            alt = at_point(models[k], m, 295, rpm)
            assert alt.inputs.design == model.inputs.design
            assert alt.inputs.requirements.base_speed_rpm == rpm


def test_sampled_bands_and_unknown_gaps():
    from examples.capability.analysis import runs

    rows = [
        {"rpm": i, "shaft_w": w} if w is not None else {"rpm": i, "error": "failed"}
        for i, w in enumerate([30000, 30001, 30002, None, 30003, 29999])
    ]
    assert runs(rows, 30000) == [[1, 2, 2], [4, 4, 1]]


def test_shift_after_coast_preserves_speed_floor():
    from examples.capability.handover import shift_set

    scenarios = shift_set([curve()], 14851.2, 19000)
    assert scenarios and scenarios[0]["changes"][0]["post_rpm"] >= 14851.2
    assert scenarios[0]["changes"][0]["pre_rpm"] < 19000
    assert scenarios[0]["rpm150"] < 19000
    assert not shift_set([curve()], 19999, 19000)


def test_no_extrapolation_at_the_ceiling():
    road = Road(ceiling=19000)
    assert np.isnan(force(curve(), 15, 150, road))
    assert elapsed(table(curve(), road), [15], [], road, 50, 150) is None
    assert np.isfinite(force(curve(), 14, 150, road))


REPORT = Path(__file__).resolve().parents[2] / "docs/validation/drive-lab/feasibility"


def published_rows(name):
    with (REPORT / name).open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def test_published_screen_curves():
    curves = {}
    for bus in ("295", "300", "355"):
        for row in published_rows(f"samples-{bus}.csv"):
            assert row["bus"] == bus
            curve = curves.setdefault((row["id"], bus), {})
            rpm = float(row["rpm"])
            assert rpm not in curve
            curve[rpm] = float(row["shaft_w"])
    summary = published_rows("summary.csv")
    assert len(curves) == len(summary) == 28 * 3
    assert sum(map(len, curves.values())) == 3810
    for row in summary:
        curve = curves.pop((row["id"], row["bus"]))
        assert curve[float(row["rpm_peak"])] == max(curve.values()) == float(row["peak_w"])
    assert len(published_rows("refined.csv")) == 243


def test_published_coupled_cases():
    cases = {case["cache"]: case for case in read(REPORT / "coverage.json")["coupled"]}
    rows = published_rows("coupled.csv")
    checks = published_rows("verification.csv")
    assert len(rows) == len(cases) == 14
    assert len(checks) == 28
    assert sum(case["valid"] for case in cases.values()) == 12
    for row in rows:
        case = cases.pop(row["cache"])
        key = (row["id"], int(row["bus"]), float(row["rpm"]), int(row["count"]))
        assert key == (case["id"], case["bus"], case["rpm"], case["count"])
        traces = [t for t in checks if (t["id"], int(t["bus"]), float(t["rpm"]), int(t["samples"])) == key]
        assert sorted(int(t["steps"]) for t in traces) == [360, 720]
        powers = [float(row[k]) for k in ("field_shaft_w", "loop360_shaft_w", "loop720_shaft_w")]
        assert powers == pytest.approx(case["shaft_w"])
        for trace in traces:
            assert float(trace["field_w"]) - float(row["iron"]) - float(row["drag"]) == pytest.approx(
                powers[0]
            )
        assert float(row["spread"]) == pytest.approx(max(powers) - min(powers))
        assert row["valid"] == str(case["valid"])
        assert row["gate"] == verdict(powers, case["valid"])
        assert row["stretch"] == verdict(powers, case["valid"], 32000)
