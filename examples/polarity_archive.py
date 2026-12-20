"""Read stored flux, torque and incremental inductance. A cache miss never starts a field solve."""
import math
from types import SimpleNamespace

import numpy as np

from srmapp.case import _fixed, map_request
from srmapp.drive.coupled import coupled_on_map, winding_map
from srmapp.evaluate import cached_raw_map
from srmapp.turns import END_IMAGE_FACTOR, ripple_limited, turns_scale
from srmcore.maps import end_winding_inductance, with_end_winding
from srmcore.maps.stroke import StrokeValues, stroke_angles, stroke_values_key
from srmcore.mesh.settings import resolve_mesh_settings


def check_work(angles, current, psi, torque, period):
    """Compare closed-loop electrical work per radian with torque on the snapped angle grid."""
    widths = np.diff(np.r_[angles, angles[0] + period])
    mid_i = (current + np.roll(current, -1, axis=0)) / 2
    d_psi = np.roll(psi, -1, axis=0) - psi
    loop = float(np.sum(mid_i * d_psi) / period)
    weighted = float(widths @ (torque + np.roll(torque, -1)) / (2 * period))
    return dict(loop_nm=loop, angle_weighted_nm=weighted, sample_mean_nm=float(np.mean(torque)))


def replay(inputs, cache, rpm, need):
    ref, i_map, _ = map_request(inputs)
    m, req = ref.machine, inputs.requirements
    raw = cached_raw_map(ref, i_map, cache_dir=cache)
    if raw is None:
        raise FileNotFoundError("no matching full map in the archive cache")
    end = end_winding_inductance(m, image_factor=END_IMAGE_FACTOR)
    w, = ripple_limited([_fixed(inputs)], with_end_winding(raw, end), m, req)
    k = turns_scale(m, w)
    pitch = 2 * math.pi / m.n_rotor_poles
    angles = stroke_angles(SimpleNamespace(settings=resolve_mesh_settings(m, ref.mesh)), pitch)
    keys = []
    work = {}

    def read(angles, phase, start):
        # Match fe_solve at unit stack ratio. Never call stroke_values, which computes missing data.
        coil = k * phase
        key = stroke_values_key(ref, angles, coil, with_l_inc=True)
        with np.load(cache / "strokes" / f"{key}.npz", allow_pickle=False) as data:
            psi, torque, inc = data["psi"], data["torque"], data["l_inc"]
        keys.append(key)
        work.update(check_work(angles, coil, psi, torque, pitch))
        return StrokeValues(angles, k * psi + k * k * end * phase, torque,
                            l_inc=k * k * (inc + end * np.eye(m.n_phases)))

    c = coupled_on_map(winding_map(raw, ref, w), m, req.bus_voltage_v, w.resistance, w.current,
                       rpm, need, read, angles, max_passes=12, continuous=True)
    return c, keys, work
