"""Build repeated poles with smooth waists and optional closed lamination windows."""
import math
from dataclasses import dataclass

import numpy as np

from examples.polarity_iron_loss import SETUP, read_setup
from srmcore.model.validator import validate_params
from srmcore.topology.imported import iron_from_loops
from srmcore.topology.primitives import Arc, Line, map_segment, rotate
from srmcore.topology.radial import _full_circle, parametric_outline


@dataclass(frozen=True)
class Shape:
    """Lengths in mm and angles in mechanical degrees. Window size is the end radius."""
    od_mm: float | None = None
    rotor_od_mm: float | None = None
    stator_arc_deg: float | None = None
    rotor_arc_deg: float | None = None
    stator_inset: float = 0
    rotor_inset: float = 0
    stator_window: float = 0
    rotor_window: float = 0


def baseline():
    return read_setup(SETUP).design.machine


def _waist(line, depth, poles):
    """Three tangent arcs return to the original flank at the tip and root."""
    a, b = np.array(line.start), np.array(line.end)
    length = np.linalg.norm(b - a)
    if not 0 < abs(depth) < length / 4 or (depth < 0 and line.tag.startswith("stator")):
        raise ValueError("inset outside the shallow-arc family")
    u = (b - a) / length
    v = np.array([-u[1], u[0]])
    pitch = 2 * math.pi / poles
    axis = round(math.atan2(*(a + b)[::-1]) / pitch) * pitch
    if np.dot(v, [-math.sin(axis), math.cos(axis)]) * np.dot(a, [-math.sin(axis), math.cos(axis)]) > 0:
        v *= -1
    r = ((length / 4)**2 + (depth / 2)**2) / depth

    def point(x, y):
        return tuple(a + x*u + y*v)

    left, right = point(length/4, depth/2), point(3*length/4, depth/2)
    return (Arc(line.start, left, point(0, r)), Arc(left, right, point(length/2, depth-r)),
            Arc(right, line.end, point(length, r)))


def _profile(boundary, depth_mm, poles):
    return tuple(piece for s in boundary for piece in
                 (_waist(s, depth_mm/1000, poles) if s.tag.endswith("_flank") and depth_mm else (s,)))


def _windows(poles, distance, radius, half_span, radial):
    if radius == 0:
        return []
    if radius < .0005:
        raise ValueError("window end radius below 0.5 mm")
    a, b = -half_span, half_span
    r = radius
    shape = (Line((a, -r), (b, -r)), Arc((b, -r), (b+r, 0), (b, 0)),
             Arc((b+r, 0), (b, r), (b, 0)), Line((b, r), (a, r)),
             Arc((a, r), (a-r, 0), (a, 0)), Arc((a-r, 0), (a, -r), (a, 0)))

    def position(pt, idx):
        x, y = pt if radial else (-pt[1], pt[0])
        return rotate((distance+x, y), idx*2*math.pi/poles)

    return [tuple(map_segment(s, lambda q: position(q, i)) for s in shape) for i in range(poles)]


def section(base, settings: Shape):
    change = {}
    for key, value in (("stator_outer_diameter", settings.od_mm), ("rotor_outer_diameter", settings.rotor_od_mm)):
        if value is not None:
            change[key] = value / 1000
    for key, value in (("stator_pole_arc", settings.stator_arc_deg), ("rotor_pole_arc", settings.rotor_arc_deg)):
        if value is not None:
            change[key] = math.radians(value)
    m = base.model_copy(update=change)
    errors = [i for i in validate_params(m) if i.severity == "error"]
    if errors:
        raise ValueError(", ".join(i.rule for i in errors))
    o = parametric_outline(m)
    loops = [_full_circle(m.stator_outer_radius, ""), _full_circle(m.shaft_radius, ""),
             _profile(o.stator_inner_boundary, settings.stator_inset, m.n_stator_poles),
             _profile(o.rotor_outer_boundary, settings.rotor_inset, m.n_rotor_poles)]
    loops += _windows(m.n_stator_poles, m.stator_outer_radius - m.stator_yoke_thickness/2,
                      settings.stator_window/1000, m.stator_outer_radius*.075, False)
    height = m.rotor_outer_radius - m.rotor_yoke_outer_radius
    loops += _windows(m.n_rotor_poles, m.rotor_yoke_outer_radius + height*.47,
                      settings.rotor_window/1000, height*.18, True)
    iron, issues = iron_from_loops(loops, m)
    if iron is None:
        raise ValueError(", ".join(i.rule for i in issues))
    return m.model_copy(update={"iron": iron})
