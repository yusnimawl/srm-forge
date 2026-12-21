"""One 2D material-removal step using a frozen field, then a fresh FE solve."""

import numpy as np
from scipy.ndimage import gaussian_filter, gaussian_filter1d
from scipy.spatial import cKDTree

from srmcore.topology.dxf_io import import_dxf, write_dxf
from srmcore.topology.imported import check_iron, iron_from_loops, to_segments
from srmcore.topology.primitives import Line, rotate


def window(xy, b, center, poles, radial, tangent, area_mm2, sides=24):
    """Minimize a regularized B² proxy at fixed area within a star-shaped sector.

    Average the squared field over copies and mirrors. Monotonize cost along
    each ray so every selected point connects to the window center. Threshold
    the resulting implicit function, then smooth and restore the area.
    """
    if not np.isfinite(b).all() or np.any(b < 0) or len(b) < 4:
        raise ValueError("invalid RMS field")
    theta = np.arange(sides) * 2 * np.pi / sides
    directions = np.column_stack([radial * np.cos(theta), tangent * np.sin(theta)])
    r = np.linspace(0, 1, 81)
    grid = directions[:, None, :] * r[None, :, None] + [center, 0.0]
    tree = cKDTree(xy)
    cost = np.zeros(grid.shape[:2])
    for a in np.arange(poles) * 2 * np.pi / poles:
        u, v = np.cos(a), np.sin(a)
        dist, indices = tree.query(grid @ [[u, v], [-v, u]], k=4)
        cost += np.average(b[indices] ** 2, weights=1 / (dist + 1e-6), axis=-1) / poles
    cost = (cost + cost[-np.arange(sides)]) / 2
    cost = gaussian_filter(cost, (1.0, 4.0), mode=("wrap", "nearest"))
    cost = cost / max(cost.mean(), 1e-10)
    phi = np.maximum.accumulate(cost + 0.65 * r**2, axis=1)
    target = area_mm2 * 1e-6

    def contour(level):
        radii = gaussian_filter1d((phi <= level).mean(axis=1), 1.0, mode="wrap")
        points = directions * radii[:, None]
        x, y = points.T
        area = (x @ np.roll(y, -1) - y @ np.roll(x, -1)) / 2
        return area, points

    lo, hi = phi.min(), phi.max()
    for _ in range(32):
        mid = (lo + hi) / 2
        if contour(mid)[0] < target:
            lo = mid
        else:
            hi = mid
    area, points = contour(hi)
    points *= np.sqrt(target / area)
    if np.max(np.linalg.norm(points / [radial, tangent], axis=1)) > 1.00001:
        raise ValueError("cut outside design region")
    # Require a convex profile with at least 1 mm across every support pair.
    edges = np.roll(points, -1, axis=0) - points
    normals = np.column_stack([-edges[:, 1], edges[:, 0]])
    normals /= np.linalg.norm(normals, axis=1)[:, None]
    offsets = points @ normals.T
    if np.any(offsets < np.diag(offsets) - 1e-10) or np.ptp(offsets, axis=0).min() < 0.001:
        raise ValueError("concave or narrow void")
    return points + [center, 0.0]


def cut(machine, fields):
    src = machine.iron
    if src.stator_holes or src.rotor_holes:
        raise ValueError("expected solid yokes")
    loops = [to_segments(s) for s in (src.stator_outer, src.rotor_bore, src.stator_bore, src.rotor_outer)]
    for name, n, center, radial, tangent, area in (
        (
            "stator",
            machine.n_stator_poles,
            machine.stator_outer_radius - machine.stator_yoke_thickness / 2,
            0.0045,
            0.009,
            32.0,
        ),
        (
            "rotor",
            machine.n_rotor_poles,
            (machine.shaft_radius + machine.rotor_yoke_outer_radius) / 2,
            0.003,
            0.005,
            12.0,
        ),
    ):
        frame = fields[name]
        pts = window(frame["xy"], frame["b"], center, n, radial, tangent, area)
        for i in range(n):
            ring = [rotate(tuple(p), i * 2 * np.pi / n) for p in pts]
            loops.append(tuple(Line(a, b) for a, b in zip(ring, ring[1:] + ring[:1])))
    plain = machine.model_copy(update={"iron": None})
    iron, issues = iron_from_loops(loops, plain)
    if iron is None:
        raise ValueError([i.rule for i in issues])
    out = machine.model_copy(update={"iron": iron})
    errors = [i.rule for i in check_iron(out) if i.severity == "error"]
    if errors:
        raise ValueError(errors)
    dxf = write_dxf(out)
    recovered, issues = import_dxf(dxf, plain)
    if recovered != iron:
        raise ValueError("DXF contours changed", [i.rule for i in issues])
    return out, dxf
