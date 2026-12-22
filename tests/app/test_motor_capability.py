"""Local runner tests. Archive integration needs the private LattePanda caches."""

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


@pytest.mark.skipif(not (ARCH / "attempt-01").exists(), reason="runner archives required")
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
