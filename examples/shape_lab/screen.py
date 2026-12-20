"""Offline, imposed-current geometry comparison. No case, drive, heat rating or hardware jobs."""
import math
import json

import numpy as np

from srmapp.losses import _side_loss, range_notes
from srmapp.pareto import pareto_mask
from srmapp.sizing.estimates import active_mass, conductor_area, series_resistance
from srmcore.fields.solution import SolveStatus
from srmcore.maps.point import solve_point
from srmcore.maps.pool import map_ordered
from srmcore.maps.run import _init_worker, _WORKER
from srmcore.maps.stroke import iron_waveforms
from srmcore.materials.library import load_material
from srmcore.mesh import build_machine_mesh
from srmcore.mesh.settings import resolve_mesh_settings
from srmcore.model.design import Design, MeshSettings
from srmcore.post.rotor_stress import OVERSPEED, SAFETY_FACTOR, STRENGTH_GRADE_ALLOWANCE
from srmcore.solvers.elastic import elastic_fe_mesh
from .study import ROOT

PATHS = 2
PITCH = math.pi / 3
TRACE = ROOT / "docs/validation/shape-lab/base.json"


def excitation(samples):
    if samples < 12 or samples % 4:
        raise ValueError("use a multiple of four, at least 12 angles")
    saved = json.loads(TRACE.read_text())
    a, currents = np.asarray(saved["angles_rad"]), np.asarray(saved["currents_a"])
    if (currents.shape != (len(a), 4) or not np.isfinite(currents).all() or
            not np.all(np.diff(a)>0) or a[0] != 0 or a[-1] >= PITCH):
        raise ValueError("expected four phases over one pitch")
    angles = np.arange(samples) * PITCH / samples
    return angles, np.column_stack([np.interp(angles, a, phase, period=PITCH) for phase in currents.T])


def _point(job):
    angle, phase = job
    # Mesh carries the physical 59 turns. Each pole takes half the phase current.
    amps = dict(zip("ABCD", phase / PATHS))
    r = solve_point(_WORKER["static"], _WORKER["design"], angle, amps, _WORKER["solver"], keep_field=True)
    if r.status == SolveStatus.NONCONVERGED or r.load_fraction != 1 or r.circuits != tuple("ABCD"):
        raise ValueError(f"invalid magnetic solve at {angle:g} rad")
    return r.torque_arkkio, r.psi / PATHS, r.b_peak, r.field.b


def mechanics(mesh, machine):
    rotor = mesh.rotor
    names = np.array([mesh.region_kind[n] for n in mesh.region_names])
    triangles = rotor.triangles[names[rotor.region_ids] == "rotor_iron"]
    used, index = np.unique(triangles, return_inverse=True)
    mat = load_material(machine.materials.rotor)
    data = mat.mechanical
    result = elastic_fe_mesh(rotor.nodes[used], index.reshape(triangles.shape), mat.density,
                             data.youngs_modulus, data.poisson_ratio, OVERSPEED*machine.max_speed_rpm*math.pi/30,
                             machine.shaft_radius, machine.rotor_outer_radius)
    usable = data.strength*(1-STRENGTH_GRADE_ALLOWANCE[data.strength_confidence])
    return dict(peak_mpa=result.peak/1e6, stress_factor=usable/result.peak,
                tip_displacement_um=result.tip_displacement*1e6)


def evaluate(m, samples, workers, progress):
    angles, phase = excitation(samples)
    settings = MeshSettings(preset="screening")
    n = resolve_mesh_settings(m, settings).band_divisions
    multiple = samples*m.n_rotor_poles
    n = math.ceil(n/multiple)*multiple
    design = Design(machine=m, mesh=MeshSettings(preset="screening", airgap_circumferential_divisions=n))
    mesh = build_machine_mesh(design)
    result = mechanics(mesh, m)
    jobs = [*zip(angles, phase), (0., np.array([80.,0.,0.,0.])), (PITCH/2, np.array([80.,0.,0.,0.]))]
    rows = map_ordered(_point, jobs, workers=workers, initializer=_init_worker,
                       initargs=(mesh, design, "ngsolve", 1), progress=progress)
    aligned, unaligned = rows[-2][1][0], rows[-1][1][0]
    rows = rows[:-2]
    t = np.array([r[0] for r in rows])
    psi = np.stack([r[1] for r in rows])
    work = float(np.sum((phase + np.roll(phase, -1, axis=0)) * (np.roll(psi, -1, axis=0) - psi))/2/PITCH)
    if not (t.mean() > 0 and aligned > 0 and unaligned > 0):
        raise ValueError("non-positive torque or linkage")
    fields = np.stack([r[3] for r in rows])
    ns, nr = len(mesh.stator.triangles), len(mesh.rotor.triangles)
    kinds = np.array([mesh.region_kind[name] for name in mesh.region_names])
    stator = fields[:, :ns][:, kinds[mesh.stator.region_ids] == "stator_iron"]
    rotor = fields[:, ns:ns+nr][:, kinds[mesh.rotor.region_ids] == "rotor_iron"]
    waves = iron_waveforms(mesh, design, angles, stator, rotor)
    rpm = json.loads(TRACE.read_text())["rpm"]
    sides = [_side_loss(w, rpm*math.pi/30, m.stack_length, thickness=m.lamination_thickness) for w in waves]
    losses = {key: float(v.hysteresis+v.classical+v.excess) for side in sides for key,v in side.regions.items()}
    result.update(torque_nm=float(t.mean()), waveform=t.tolist(), ripple=float(np.ptp(t)/t.mean()),
                  rms_a=np.sqrt((phase**2).mean(axis=0)).tolist(), peak_a=float(np.abs(phase).max()),
                  flux_wb=float(aligned), saliency=float(aligned/unaligned), peak_t=float(max(r[2] for r in rows)),
                  iron_w=sum(losses.values()), regions_w=losses, notes=range_notes(sides),
                  work_nm=work, divisions=n)
    return result


def options(machine, em, stack_mm, rms_cap):
    rows = []
    for length in stack_mm:
        if not math.isfinite(length) or length <= 0:
            raise ValueError("stack length must be positive and finite")
        m = machine.model_copy(update={"stack_length":length/1000})
        factor = m.stack_length/machine.stack_length
        area = conductor_area(m)
        resistance = series_resistance(m, m.turns_per_pole, area, 120.)/PATHS**2
        density = max(em["rms_a"])/(PATHS*area)/1e6
        dc = resistance * sum(i*i for i in em["rms_a"])
        iron = em["iron_w"] * factor
        excluded = []
        if em["stress_factor"] < SAFETY_FACTOR:
            excluded.append("Low overspeed stress factor")
        if density > rms_cap:
            excluded.append(f"Above {rms_cap:g} A/mm² winding screen")
        if em["peak_a"] > 170:
            excluded.append("Above 170 A before ripple")
        rows.append(dict(stack_mm=length, mass_kg=active_mass(m).total, torque_nm=em["torque_nm"]*factor,
                         saliency=em["saliency"], ripple=em["ripple"], stress_factor=em["stress_factor"],
                         flux_wb=em["flux_wb"]*factor, j_rms=density, dc_w=dc, iron_w=iron,
                         heat_flux=(dc+iron)/(math.pi*m.stator_outer_diameter*m.stack_length)/1000,
                         excluded=excluded, front=False))
    return rows


def mark_front(rows):
    goals = dict(mass_kg=False, torque_nm=True, ripple=False, saliency=True, stress_factor=True,
                 iron_w=False, dc_w=False, heat_flux=False)
    pool = [r for r in rows if not r["excluded"]]
    for r in rows:
        r["front"] = False
    matrix = [[r[k] for k in goals] for r in pool]
    if not np.isfinite(matrix).all():
        raise ValueError("non-finite objective")
    for r, on_front in zip(pool, pareto_mask(np.array(matrix), list(goals.values()))):
        r["front"] = bool(on_front)
