import numpy as np
import pytest
from conftest import make_8_6

from srmapp.cooling import CoolingSetup, coefficients
from srmapp.sizing.estimates import coil_side_area
from srmapp.sizing.winding import Winding
from srmapp.thermal_network import build_network
from srmcore.materials.library import load_material
from srmcore.mesh.static import build_static_mesh
from srmcore.model.design import Design, MeshSettings
from srmcore.thermal.domain import thermal_domain
from srmcore.thermal.homogenise import hashin_shtrikman_lower, milton_k

CU = make_8_6()
CU = getattr(CU, "machine", CU)
AL = CU.model_copy(update={"materials": CU.materials.model_copy(update={"coil": "aluminium_1350"})})
DOM = thermal_domain(build_static_mesh(Design(machine=CU, mesh=MeshSettings(preset="screening"))), CU)
TURNS, AREA = 20, 2e-6
FILL = TURNS * AREA / coil_side_area(CU)
W = Winding(turns=TURNS, strands=1, copper_area=AREA, current=10.0, resistance=0.1, copper_mass=1.0, wire=None)
SETUP = CoolingSetup()


def net(machine, u=frozenset()):
    co = coefficients(SETUP, machine, 3000.0, u, None, fill=FILL)
    return build_network(DOM, machine, W, FILL, co, SETUP), co


def _end_capacity(n):
    return np.array([lump.capacity for lump in n.problem.lumps if lump.name.startswith("end_") and lump.name not in ("end_space", "end_caps")])


def test_network_uses_coil_material():
    ratio = (2703.0 * 896.9) / (8890.0 * 385.2)
    ncu, _ = net(CU)
    nal, _ = net(AL)
    coil = DOM.element_kind == "coil"
    assert np.allclose(nal.problem.capacity[coil] / ncu.problem.capacity[coil], ratio, rtol=1e-12)
    assert np.allclose(_end_capacity(nal) / _end_capacity(ncu), ratio, rtol=1e-12)


def test_cooling_uses_coil_material():
    resin = coefficients(SETUP, AL, 3000.0, frozenset(), None, fill=FILL).k_cross_wire
    assert resin == pytest.approx(milton_k(FILL, 256.0, _resin(AL), _xi(AL)), rel=1e-12)
    hs = coefficients(SETUP, AL, 3000.0, frozenset({"cross_wire"}), None, fill=FILL).k_cross_wire
    assert hs == pytest.approx(hashin_shtrikman_lower(FILL, 256.0, _resin(AL)), rel=1e-12)


def _resin(machine):
    from srmapp.cooling import K_RESIN
    return K_RESIN[0]


def _xi(machine):
    from srmapp.cooling import MILTON_XI_REFERENCE
    return MILTON_XI_REFERENCE


def test_copper_unchanged():
    cu = load_material("copper")
    n, co = net(CU)
    coil = DOM.element_kind == "coil"
    assert np.all(n.problem.capacity[coil] == FILL * cu.density * cu.thermal.specific_heat)
    assert co.k_cross_wire == pytest.approx(milton_k(FILL, 391.1, _resin(CU), _xi(CU)), rel=1e-12)


def test_coil_without_thermal_block_is_refused():
    no_thermal = CU.model_copy(update={"materials": CU.materials.model_copy(update={"coil": "M19"})})
    with pytest.raises(ValueError):
        coefficients(SETUP, no_thermal, 3000.0, frozenset(), None, fill=FILL)
