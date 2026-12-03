import json

import pytest
import iron_factor as itf


def _p(f, ratio, conduction="single pulse", machine="kiyota_16p3"):
    return itf.Point(machine, "x", "torque", f, conduction, 1.0, 0.0, 0.0, 0.0, 1.0, ratio, ratio)


def test_round_up():
    assert itf.round_up(3.204) == 3.3 and itf.round_up(3.0) == 3.0 and itf.round_up(0.1 + 0.2) == 0.3


def test_corrected_ratio():
    assert itf.corrected_ratio(4400.0, 0.0, 400.0, 451.0) == pytest.approx(4000.0 / 451.0)
    assert itf.corrected_ratio(20.6, 1.8, 0.0, 4.53) == pytest.approx(22.4 / 4.53)
    with pytest.raises(ValueError):
        itf.corrected_ratio(100.0, 0.0, 101.0, 10.0)


def test_curve_bands_half_open():
    pts = [_p(554, 3.11), _p(1500, 2.6), _p(2780, 5.83), _p(1740, 8.1, "continuous"), _p(2780, 11.2, "continuous")]
    assert itf.curve(pts, "single pulse", itf.SINGLE_NODES) == ((1500.0, 3.2), (2780.0, 5.9))
    assert itf.curve(pts, "continuous", itf.CONTINUOUS_NODES) == ((1740.0, 8.1), (2780.0, 11.2))
    with pytest.raises(ValueError):
        itf.curve(pts[:2], "single pulse", itf.SINGLE_NODES)


def test_curve_refuses_point_above_last_node():
    with pytest.raises(ValueError):
        itf.curve([_p(1000, 2.0), _p(3000, 2.0)], "single pulse", itf.SINGLE_NODES)


def test_uncovered_finds_point_between_nodes():
    single = ((1500.0, 3.0), (2780.0, 5.0))
    cont = ((1740.0, 8.0), (2780.0, 11.0))
    assert itf.uncovered([_p(2140.0, 4.1)], single, cont)            # curve reads 4.0 there
    assert not itf.uncovered([_p(2140.0, 3.9), _p(1000.0, 7.9, "continuous")], single, cont)


def _ac(low):
    return dict(ac_copper_low_w=low, ac_copper_lf_w=2 * low)


def test_record_readers(tmp_path):
    k = dict(stator_yoke=0.0163, points=[dict(
        name="a", f_elec_hz=554.0, measured_iron_w=4400.0, dc_copper_check=dict(model_w=6.7, table_w=6.8),
        torque=dict(conduction="single pulse", model_iron_w=451.0, **_ac(400.0)), current=None)])
    m = dict(rows=[dict(table=5, index=0, measured_iron_w=20.6, nominal=dict(
        f_elec_hz=155.0, conduction="single pulse", iron_w=4.53, stray_addback_w=1.8, **_ac(0.0)), shifted=None)])
    (tmp_path / "k.json").write_text(json.dumps(k))
    (tmp_path / "m.json").write_text(json.dumps(m))
    (kp,) = itf.kiyota_points(tmp_path / "k.json", "kiyota_16p3")
    assert kp.ratio == pytest.approx(4000.0 / 451.0) and kp.ratio_raw == pytest.approx(4400.0 / 451.0)
    (mp,) = itf.materu_points(tmp_path / "m.json")
    assert mp.name == "T5.1" and mp.ratio == pytest.approx(22.4 / 4.53)


RECORD_READY = itf.RECORD.exists()


@pytest.mark.skipif(not RECORD_READY, reason="record written by tools/iron_factor.py in Task 6 Step 4")
def test_kiyota_dc_copper_matches_table_iii():
    rec = itf.load_record()
    for c in rec["dc_copper_check"].values():
        assert c["model_w"] == pytest.approx(c["table_w"], rel=0.15)
