"""Independent checks at fixed current vectors near the interrupted replay."""

import resource
import time

import numpy as np

from srmapp.drive.coupled import fe_solve
from srmcore.mesh import build_machine_mesh

from .m01 import FIELDS, PITCH, TOP, magnetics, read, require, save, sha


def trace(root, name):
    path = root / (name + ".bin")
    info = read(root / (name + ".json"))
    require(
        sha(path) == info["sha256"] and info["stop"] == "non-positive incremental response",
        "unexpected trace",
    )
    return np.fromfile(path).reshape(info["rows"], FIELDS)


def local(table, pitch, i):
    """Reconstruct the flux, differential matrix and coenergy in NumPy."""
    rows, di = table
    n = len(rows)
    m = (rows.shape[1] - 24) // 2
    x = (pitch - np.arange(4) / 4) % 1 * n
    k = x.astype(int)
    f = x - k
    t = (1 - f[:, None]) * rows[k % n] + f[:, None] * rows[(k + 1) % n]
    w, b = t[0, -24:-16].reshape(2, 4)
    mat = t[0, -16:].reshape(4, 4)
    j = np.arange(4)
    l = np.minimum(m - 2, (i / di).astype(int))
    slope = (t[j, l + 1] - t[j, l]) / di
    h = i - l * di
    psi = t[j, l] + slope * h
    area = t[j, m + l] + (psi + t[j, l]) * h / 2
    return w * psi + b + mat @ i, np.diag(slope * w) + mat, w @ area + (b + mat @ i / 2) @ i


def point(table, pitch, i):
    flux, jac, _ = local(table, pitch, i)
    h = 1e-7
    torque = (local(table, pitch + h, i)[2] - local(table, pitch - h, i)[2]) / (2 * h * PITCH)
    return stats(flux, jac, torque)


def stats(flux, jac, torque):
    return {
        "wb_turn": flux,
        "incremental_uh": jac * 1e6,
        "min_uh": np.linalg.eigvalsh(jac).min() * 1e6,
        "nm": torque,
    }


def validate(root, model, w, raw, table, check):
    started = time.monotonic()
    x = trace(root, "refine")
    path = root / "field.json"
    key = sha(root / "refine.bin") + sha(root / "input.json")
    if path.exists():
        require(read(path)["key"] == key, "field checkpoint drift")
        return
    mesh = build_machine_mesh(model.ref)
    check()
    count = mesh.settings.band_divisions // 6
    pitch = x[:, 0] * TOP / 10
    peak = np.argmax(x[:, 3:7].max(1))
    ticks = np.floor(pitch[[peak, -1]] * count).astype(int)
    sample = ticks / count
    angles = np.r_[ticks, ticks[-1] + 1] % count / count
    currents = np.array([np.interp(sample, pitch, col) for col in x[:, 3:7].T]).T
    currents = np.vstack([currents, x[-1, 3:7]])

    def cancel():
        check()
        return False

    solve = fe_solve(mesh, model.ref, w, workers=3, cache_dir=root / "checks", cancel=cancel)
    field = solve(angles * PITCH, currents, None)
    check()
    fine = magnetics(model, w, raw, 2080)
    probes = []
    for j, (a, i) in enumerate(zip(angles, currents, strict=True)):
        probes.append(
            {
                "label": ["near_peak", "before_stop", "frozen_neighbor"][j],
                "deg": a * 60,
                "amps": i,
                "time_us": sample[j] * 1e7 / TOP if j < 2 else None,
                "local": point(table, a, i),
                "fine": point(fine, a, i),
                "fe": stats(field.psi[j], field.l_inc[j], field.torque[j]),
            }
        )
    save(
        path,
        {
            "key": key,
            "probes": probes,
            "seconds": time.monotonic() - started,
            "parent_peak_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            "child_peak_kib": resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
        },
    )
