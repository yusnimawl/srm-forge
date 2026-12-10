import pytest
from conftest import make_8_6

from srmapp.requirements import Requirements
from srmapp.sizing import estimates as est
from srmapp.sizing.winding import density_windings, fixed_winding, max_mmf

P = make_8_6()
COPPER = P.fill_factor * est.coil_side_area(P)


def _req(**kw):
    values = dict(peak_power_w=1000.0, peak_torque_nm=3.2, base_speed_rpm=3000.0, max_speed_rpm=6000.0)
    values.update(kw)
    return Requirements(**values)


def test_device_peak_windings_all_carry_it_within_the_screen():
    ws = density_windings(P, _req(phase_current_a=170.0), 20e6, max_turns=500)
    assert ws and all(w.current == 170.0 for w in ws)
    assert all(w.current_density <= 80e6 * (1 + 1e-9) for w in ws)
    assert len(ws) < 2 * 500    # the many-turn windings are above the screen


def test_screen_argument_bounds_the_density():
    ws = density_windings(P, _req(phase_current_a=170.0), 20e6, max_turns=60, j_peak_max=40e6)
    assert ws and all(w.current_density <= 40e6 * (1 + 1e-9) for w in ws)


def test_without_a_device_peak_the_list_is_unchanged():
    for w in density_windings(P, _req(), 20e6, max_turns=40):
        assert w.current == pytest.approx(20e6 * w.copper_area * w.paths)


def test_fixed_winding_carries_the_device_peak_or_names_turns():
    w = fixed_winding(P, _req(phase_current_a=170.0), turns=40, strands=1, paths=1, wire=None, j_peak=20e6)
    assert w.current == 170.0
    with pytest.raises(ValueError, match="^turns 500 "):
        fixed_winding(P, _req(phase_current_a=170.0), turns=500, strands=1, paths=1, wire=None, j_peak=20e6)


def test_max_mmf_covers_the_device_peak_windings():
    req = _req(phase_current_a=170.0)
    top = max_mmf(P, req, 20e6, 80e6)
    ws = density_windings(P, req, 20e6, j_peak_max=80e6)
    assert top == max(w.turns * w.coil_current for w in ws) <= 80e6 * COPPER * (1 + 1e-9)


def test_ripple_note_names_the_device_peak_for_a_ripple_limited_density_winding():
    from test_app_ripple import MACHINE, _map, _req as rreq, _winding
    from srmapp.turns import ripple_limited, ripple_note
    r, req = _map(), rreq()
    (w,) = ripple_limited([_winding(MACHINE.turns_per_pole, req.phase_current_a)], r, MACHINE, req)
    assert w.current < req.phase_current_a
    assert "100 A device peak" in ripple_note(r, MACHINE, w, req, j_peak=20e6)
