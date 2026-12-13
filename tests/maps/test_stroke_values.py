"""Flux linkage and torque over a stroke with every phase excited (`stroke_values`) on the 8/6 screening mesh."""
import math

import numpy as np
import pytest

from conftest import make_8_6
from srmcore.fields.solution import SolveStatus
from srmcore.maps import stroke
from srmcore.maps.point import PointResult, solve_point
from srmcore.maps.stroke import phase_currents, stroke_angles, stroke_fields, stroke_key, stroke_values, stroke_values_key
from srmcore.mesh import build_machine_mesh
from srmcore.model.design import Design, MeshSettings
from srmcore.model.errors import MapFailed
from srmcore.solvers.factory import make_solver

DESIGN = Design(machine=make_8_6(), mesh=MeshSettings(preset="screening"))
TAU = 2 * math.pi / DESIGN.machine.n_rotor_poles
N_T = 4
CIRCUITS = ("A", "B", "C", "D")


@pytest.fixture(scope="module")
def static():
    return build_machine_mesh(DESIGN)


@pytest.fixture(scope="module")
def angles(static):
    return stroke_angles(static, TAU, N_T)


def test_one_phase_equals_solve_point(static, angles):
    currents = np.zeros((N_T, 4))
    currents[:, 0] = [3.0, 9.0, 15.0, 6.0]
    v = stroke_values(static, DESIGN, angles, currents, workers=1)
    adapter = make_solver("ngsolve")
    for k, a in enumerate(angles):
        p = solve_point(static, DESIGN, float(a), dict(zip(CIRCUITS, currents[k])), adapter)
        np.testing.assert_allclose(v.psi[k], p.psi, rtol=1e-12, atol=1e-15)
        assert v.torque[k] == pytest.approx(p.torque_arkkio, rel=1e-12, abs=1e-15)
    assert v.psi.shape == (N_T, 4) and v.torque.shape == (N_T,) and v.a.shape[0] == N_T


@pytest.mark.slow
def test_all_phases_differ_from_the_sum_when_saturated(static, angles):
    # Phases A and B both at 20 A: the saturated iron makes the coupled torque differ from the two one-phase torques.
    both = np.zeros((N_T, 4))
    both[:, :2] = 20.0
    only = [np.where(np.arange(4) == j, 20.0, 0.0) * np.ones((N_T, 1)) for j in (0, 1)]
    v = stroke_values(static, DESIGN, angles, both, workers=1)
    parts = [stroke_values(static, DESIGN, angles, c, workers=1) for c in only]
    summed = parts[0].torque + parts[1].torque
    assert np.abs(v.torque - summed).max() > 1e-3 * np.abs(summed).max()


def test_cache_hit_and_own_key(static, angles, tmp_path):
    currents = phase_currents(np.array([0.0, 8.0, 16.0, 4.0]), 4)
    calls = []
    first = stroke_values(static, DESIGN, angles, currents, workers=1, cache_dir=tmp_path,
                          progress=lambda d, n: calls.append(d))
    second = stroke_values(static, DESIGN, angles, currents, workers=1, cache_dir=tmp_path,
                           progress=lambda d, n: calls.append(d))
    assert len(calls) == N_T
    assert np.array_equal(first.psi, second.psi) and np.array_equal(first.torque, second.torque)
    assert second.a is None and first.a is not None
    key = stroke_values_key(DESIGN, angles, currents)
    assert key != stroke_key(DESIGN, angles, currents)
    assert [p.stem for p in (tmp_path / "strokes").glob("*.npz")] == [key]


def test_warm_start_equals_cold(static, angles):
    angles = angles[1:3]
    currents = phase_currents(np.array([0.0, 8.0, 16.0, 4.0]), 4)[1:3]
    first = stroke_values(static, DESIGN, angles, currents, workers=1)
    cold = stroke_values(static, DESIGN, angles, currents * 1.03, workers=1)
    warm = stroke_values(static, DESIGN, angles, currents * 1.03, workers=1, start=first.a)
    np.testing.assert_allclose(warm.psi, cold.psi, rtol=1e-9, atol=1e-12)
    np.testing.assert_allclose(warm.torque, cold.torque, rtol=1e-9, atol=1e-9)


def test_failed_point_raises_and_writes_no_cache(static, angles, tmp_path, monkeypatch):
    def fake(static, design, angle, currents, solver, **kw):
        return PointResult(angle=angle, circuits=(), currents=np.zeros(4), psi=np.zeros(4), torque_arkkio=0.0,
                           torque_virtual_work=0.0, energy=0.0, coenergy=0.0, pole_force=np.zeros((8, 2)),
                           status=SolveStatus.NONCONVERGED, iterations=1, fallbacks=(), load_fraction=0.5)

    monkeypatch.setattr(stroke, "solve_point", fake)
    with pytest.raises(MapFailed, match="rotor angle"):
        stroke_values(static, DESIGN, angles, np.ones((N_T, 4)), workers=1, cache_dir=tmp_path)
    assert not list(tmp_path.glob("strokes/*"))


def test_shapes_checked(static, angles):
    with pytest.raises(ValueError, match="currents"):
        stroke_values(static, DESIGN, angles, np.ones((N_T, 3)), workers=1)
    with pytest.raises(ValueError, match="start"):
        stroke_values(static, DESIGN, angles, np.ones((N_T, 4)), workers=1, start=[None] * (N_T - 1))


def test_fields_cache_key_unchanged(angles):
    # stroke_values leaves the stroke-field key as it was: it hashes the same provenance tag.
    currents = np.ones((N_T, 4))
    prov = stroke.provenance(DESIGN, angles, currents.ravel(), f"stroke{currents.shape}", make_solver("ngsolve"))
    assert stroke_key(DESIGN, angles, currents) == stroke.provenance_hash(prov)
