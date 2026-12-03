import json

import pytest
import iron_factor as itf


def _p(f, ratio, conduction="single pulse", machine="kiyota_16p3"):
    return itf.Point(machine, machine.split("_")[0], "x", "torque", f, conduction, 1.0, 0.0, 0.0, 0.0, 1.0, ratio, ratio)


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


def test_old_curves_are_the_pre_rederivation_literals():
    assert itf.OLD_CURVES == dict(single=((1500.0, 3.3), (2780.0, 7.0)), continuous=((1740.0, 10.9), (2780.0, 13.0)))


def _write_records(tmp_path, materu_measured):
    def kp(name, f, conduction, measured):
        return dict(name=name, f_elec_hz=f, measured_iron_w=measured,
                    dc_copper_check=dict(model_w=6.7, table_w=6.8) if name == "a" else None,
                    torque=dict(conduction=conduction, model_iron_w=100.0, **_ac(0.0)), current=None)
    rows = [kp("a", 1000.0, "single pulse", 300.0), kp("b", 2780.0, "single pulse", 500.0),
            kp("c", 1740.0, "continuous", 800.0), kp("d", 2780.0, "continuous", 1100.0)]
    for y in (0.0163, 0.0155):
        (tmp_path / f"k{y}.json").write_text(json.dumps(dict(stator_yoke=y, points=rows)))
    m = dict(rows=[dict(table=4, index=0, measured_iron_w=materu_measured, nominal=dict(
        f_elec_hz=155.0, conduction="single pulse", iron_w=4.0, stray_addback_w=0.0, **_ac(0.0)), shifted=None)])
    (tmp_path / "m.json").write_text(json.dumps(m))
    return ([str(tmp_path / "k0.0163.json"), str(tmp_path / "k0.0155.json")], str(tmp_path / "m.json"))


def test_main_writes_record_and_refuses_uncovered(tmp_path):
    k, m = _write_records(tmp_path, 12.0)                      # Materu ratio 3.0, inside the Kiyota band
    out = tmp_path / "out.json"
    rec = itf.main(["--kiyota", *k, "--materu", m, "--json", str(out)])
    assert json.loads(out.read_text()) == json.loads(json.dumps(rec))
    assert {"rule", "points", "curves", "chosen", "uncovered", "ac_copper_band", "stray", "old_curves",
            "srmapp_version", "dc_copper_check"} <= rec.keys()
    assert {p["machine"] for p in rec["points"]} == {"kiyota_16p3", "kiyota_15p5", "materu"}
    assert rec["uncovered"] == [] and set(rec["curves"]) == {"all_machines", "kiyota_only", "per_machine"}
    assert rec["curves"]["all_machines"]["single"][0] == [1500.0, 3.0] or rec["curves"]["all_machines"]["single"][0] == (1500.0, 3.0)
    k, m = _write_records(tmp_path, 20.0)                      # Materu ratio 5.0 above the Kiyota-only 1500 Hz node
    with pytest.raises(SystemExit):
        itf.main(["--kiyota", *k, "--materu", m, "--chosen", "kiyota_only", "--json", str(out)])
    assert json.loads(out.read_text())["uncovered"][0]["machine"] == "materu"


def test_per_machine_nodes_from_data():
    pts = [_p(154.93, 4.94, machine="materu"), _p(100.0, 2.0, machine="materu"), _p(554.0, 1.6), _p(554.0000001, 1.7),
           _p(1500.0, 1.5), _p(2780.0, 3.0)]
    nodes = itf.per_machine_nodes(pts)
    assert nodes == (154.93, 554.0000001, 1500.0, 2780.0)
    assert itf.curve(pts, "single pulse", nodes) == ((154.93, 5.0), (554.0000001, 1.7), (1500.0, 1.5), (2780.0, 3.0))


def test_per_machine_empty_band_and_missing_machine_raise():
    with pytest.raises(ValueError):
        itf.curve([_p(154.93, 4.9, machine="materu"), _p(1500.0, 1.5), _p(2780.0, 3.0)], "single pulse",
                  (154.93, 554.0, 1500.0, 2780.0))
    with pytest.raises(ValueError):
        itf.per_machine_nodes([_p(554.0, 1.6)])


def test_per_machine_holds_within_machine_only():
    pts = [_p(154.93, 4.94, machine="materu"), _p(553.6, 1.66, machine="kiyota_15p5"),
           _p(1500.0, 1.4, machine="kiyota_16p3"), _p(2780.0, 3.4)]
    single, held = itf.per_machine_single(pts)
    assert single == ((154.93, 5.0), (553.6, 1.7), (1500.0, 1.7), (2780.0, 3.4))   # Materu -> Kiyota drop kept
    assert [h["f_hz"] for h in held] == [1500.0] and held[0]["own"] == 1.4 and "15p5" in held[0]["set_by"]


def test_continuous_curve_held_within_kiyota():
    pts = [_p(1740.0, 5.3, "continuous", "kiyota_16p3"), _p(2780.0, 3.5, "continuous", "kiyota_15p5")]
    cont, held = itf._held_curve(pts, "continuous", itf.CONTINUOUS_NODES)
    assert cont == ((1740.0, 5.3), (2780.0, 5.3))
    assert held == [dict(conduction="continuous", f_hz=2780.0, own=3.5, held=5.3, set_by="kiyota_16p3 x torque")]
