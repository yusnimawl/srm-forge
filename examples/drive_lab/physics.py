"""Falsification checks at a common electromagnetic load, separate from a bike rating."""

import math

import numpy as np

from examples.shape_lab.screen import mechanics
from srmapp.cooling import coefficients
from srmapp.drive.coupled import uncoupled_on_map
from srmapp.losses import range_notes, stroke_losses
from srmapp.mechanical import mechanical_loss
from srmapp.thermal import peak_transient
from srmapp.thermal_load import load_fn, point_heat
from srmapp.thermal_network import build_network
from srmapp.turns import rescale_turns, turns_scale
from srmcore.maps.stroke import stroke_angles
from srmcore.mesh import build_machine_mesh
from srmcore.thermal.domain import thermal_domain
from srmcore.thermal.model import Temperatures
from srmcore.thermal.solve import ThermalSolver


def fields(model, rpm, cache, workers, em_w=20000.0, samples=16):
    """Impose the map-derived phase currents together, sampling iron in both frames."""
    ref = model.ref
    req = model.inputs.requirements
    actual, m, w, result = model.design(ref.machine.stack_length * 1000)
    mesh = build_machine_mesh(ref)
    angles = stroke_angles(mesh, 2 * math.pi / m.n_rotor_poles, samples)
    scale = turns_scale(m, w)
    drive = uncoupled_on_map(
        rescale_turns(result, scale),
        m,
        req.bus_voltage_v,
        w.resistance,
        w.current,
        rpm,
        em_w / (rpm * math.pi / 30),
        angles,
        allowance=0.0,
    )
    if drive is None or drive.first.i_rms > model.inputs.j_limit * w.copper_area * w.paths:
        raise ValueError("common load outside the current or voltage screen")
    loss = stroke_losses(
        mesh,
        ref,
        angles,
        drive.currents * scale,
        rpm,
        workers=workers,
        cache_dir=cache,
        cut_process=req.cut_process,
    )
    return actual, mesh, w, drive.first, loss


def transient(model, data, rpm, initial_c=65.0, duration_s=10.0):
    """Fixed waveform. Use regional FE heat, nominal mechanics and temperature-dependent DC."""
    actual, mesh, w, trace, loss = data
    req = model.inputs.requirements
    domain = thermal_domain(mesh, model.ref.machine)
    fill = actual.fill_factor
    coeff = coefficients(req.cooling, actual, rpm, frozenset(), None, fill=fill)
    net = build_network(
        domain,
        actual,
        w,
        fill,
        coeff,
        req.cooling,
        iron_materials=(actual.materials.stator, actual.materials.rotor),
    )
    mech = mechanical_loss(actual, req.bearing, rpm)
    heat = point_heat(loss, trace, domain, mesh, w, None, actual, req.winding_temperature_c, 1.0, rpm, mech)
    solver = ThermalSolver(net.problem)
    start = Temperatures(
        np.full(len(domain.nodes), initial_c),
        {l.name: initial_c for l in net.problem.lumps if l.fixed_c is None},
    )
    _, steps, hot = peak_transient(solver, start, load_fn(heat, net, actual, w), duration_s)
    return dict(
        rpm=rpm,
        initial_c=initial_c,
        duration_s=duration_s,
        steps=steps,
        hot_spot_c=hot.temperature_c,
        location=hot.location,
        limit_c=req.hot_spot_limit_c,
        em_kw=trace.torque_avg * rpm * math.pi / 30000,
        dc_w_at_120=trace.copper_dc_w,
        nominal_iron_w=loss.iron_w,
        cut_edge_rel=loss.cut_edge_rel,
        mechanical_w=mech.total_w,
        notes=range_notes(loss.sides),
        **mechanics(mesh, actual),
    )
