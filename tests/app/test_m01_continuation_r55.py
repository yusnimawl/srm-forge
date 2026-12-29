"""Verify exact window coverage and fail closed on an incomplete prefix."""

import pytest

from examples.converter.r55.run import ENDS, PITCH, START, cached


def test_clock_and_coverage():
    assert START == 2425000 and ENDS[-1] == 5589300
    for j, end in enumerate(ENDS, 1):
        assert end % 100 == 0
        assert 0 <= end - START - PITCH * j < 100


def test_archive_cannot_redispatch(tmp_path):
    with pytest.raises(ValueError, match="missing archived"):
        cached(tmp_path, "absent", {}, lambda: pytest.fail("no new solve"))


def test_grid_disagreement_precedes_settling():
    from examples.converter.r56.run import evaluate, within

    d = {"peak_a": 1, "rms_a": 0.5, "conversion_span_w": 50}
    assert within(d)
    for k, value in d.items():
        assert evaluate({}, {"difference": {**d, k: value + 1e-6}}) == "refine grid"


def test_saved_six_pitches():
    from examples.converter.r55_report import DEST, read
    from examples.converter.r56.run import evaluate, within

    a, b = read(DEST / "windows.json")
    assert within(a["difference"]) and within(b["difference"])
    assert evaluate(a, b) == "building"
    assert evaluate(b, b) == "check settling"
    assert b["fine"]["powers_w"]["converted_torque"] == pytest.approx(
        28277.058, abs=0.001
    )
