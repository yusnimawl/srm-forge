import copy
import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("rating_compare", Path(__file__).parents[2] / "examples" / "rating_compare.py")
rc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rc)

REC = dict(speeds=[dict(continuous_nm=2.0, peak_nm=3.0)],
           strokes=[dict(ask_nm=1.0, torque_avg_nm=1.1, iron_w=5.0), dict(ask_nm=2.0, torque_avg_nm=2.1, iron_w=6.0)])


def test_equal_and_close_records_pass():
    b = copy.deepcopy(REC)
    b["strokes"][1]["iron_w"] = 6.0 * (1 + 1e-8)
    worst, ok = rc.compare(REC, b)
    assert ok and 0 < worst["iron_w"] < 1e-6


def test_large_difference_or_stroke_count_fails():
    b = copy.deepcopy(REC)
    b["speeds"][0]["peak_nm"] = 3.1
    assert not rc.compare(REC, b)[1]
    b = copy.deepcopy(REC)
    b["strokes"].pop()
    assert not rc.compare(REC, b)[1]
