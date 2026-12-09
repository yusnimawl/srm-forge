import pytest
from conftest import make_8_6

from srmapp.sizing.estimates import conductor_area, copper_mass, series_resistance
from srmcore.materials.library import available_materials, load_material
from srmcore.materials.schema import ConductorMaterial


def test_aluminium_loads():
    m = load_material("aluminium_1350")
    assert isinstance(m, ConductorMaterial)
    assert "aluminium_1350" in available_materials()
    assert (m.resistivity, m.temperature_coefficient, m.density) == (2.7898e-8, 0.00408, 2703.0)
    assert (m.thermal.conductivity, m.thermal.specific_heat, m.thermal.expansion) == (256.0, 896.9, 23.8e-6)
    assert m.thermal.confidence == "C"


def test_aluminium_resistance_and_mass():
    cu = make_8_6()
    cu = getattr(cu, "machine", cu)
    al = cu.model_copy(update={"materials": cu.materials.model_copy(update={"coil": "aluminium_1350"})})
    a = conductor_area(cu)
    rho = load_material("aluminium_1350").resistivity_at(120.0) / load_material("copper").resistivity_at(120.0)
    assert series_resistance(al, 20, a, 120.0) / series_resistance(cu, 20, a, 120.0) == pytest.approx(rho, rel=1e-12)
    assert copper_mass(al, 20, a) / copper_mass(cu, 20, a) == pytest.approx(2703.0 / 8890.0, rel=1e-12)
