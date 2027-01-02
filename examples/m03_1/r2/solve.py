"""Keep the capability solver's original campaign guards with a separate field mesh."""

import time

import numpy as np

from examples.capability import coupled as c
from srmcore.model.validator import require_valid

from ..common import digest, read, require, sha, write


def identify(motor, ref, control, count, bus, rpm):
    return digest(
        ["M03B-r2", motor, ref.model_dump(mode="json"), control, count, bus, rpm]
    )


def resume(folder, identity):
    if (folder / "bind.json").exists():
        require(read(folder / "bind.json") == identity, "case change")
    else:
        require(not any(folder.iterdir()), "unbound cache")
        write(folder / "bind.json", identity)
    for kind in ("field", "loss"):
        path = folder / f"{kind}.json"
        if path.exists():
            existing = read(path)
            require(
                existing["cache"] == identity["key"]
                and existing["field_sha"] == sha(folder / "field.npz"),
                "corrupt field checkpoint",
            )


def solve(folder, model, ref, motor, control, count, key, cancel):
    start = time.monotonic()
    req = model.inputs.requirements
    rpm, bus = req.base_speed_rpm, req.bus_voltage_v
    a, m, w, _ = model.design(motor["mm"])
    require_valid(ref)
    require(
        ref.machine == model.ref.machine and count % m.n_phases == 0, "field identity"
    )
    cache = folder / "cache"
    warm = None
    mesh = c.build_machine_mesh(ref)
    divisions = mesh.settings.band_divisions
    require(divisions % (count * m.n_rotor_poles) == 0, "band")
    angles = c.stroke_angles(mesh, 2 * np.pi / m.n_rotor_poles, count)
    require(
        len(angles) == count
        and np.allclose(
            angles,
            np.arange(count) * 2 * np.pi / (count * m.n_rotor_poles),
            rtol=0,
            atol=1e-12,
        ),
        "angles",
    )
    sizes = {
        "band": divisions,
        "stator_triangles": len(mesh.stator.triangles),
        "rotor_triangles": len(mesh.rotor.triangles),
    }
    if not (folder / "field.json").exists():
        seed = c.initial(model, angles, control)
        step = c.fe_solve(mesh, ref, w, workers=7, cache_dir=cache, cancel=cancel)
        times = []
        last = None

        def capture(x, i, start):
            nonlocal last
            if cancel():
                raise RuntimeError("paused")
            clock = time.monotonic()
            last = step(x, i, start)
            times.append(time.monotonic() - clock)
            return last

        fit = c.settle_stroke(
            seed,
            m,
            bus,
            w.resistance,
            rpm,
            seed.em_nm,
            capture,
            tol=0.001,
            max_passes=8,
        )
        warm = last.a
        np.savez(
            folder / "field.npz",
            angles=angles,
            currents=fit.currents,
            psi=last.psi,
            l_inc=last.l_inc,
            torque=last.torque,
        )
        field = {
            "id": motor["id"],
            "kg": motor["kg"],
            "cache": key,
            "field_sha": sha(folder / "field.npz"),
            "control": control,
            "count": count,
            "rpm": rpm,
            "bus": bus,
            "passes": fit.passes,
            "change": fit.last_change,
            "strength": fit.strength,
            "residual": fit.flux_residual,
            "settled": bool(c.qualified(fit)),
            "pass_seconds": times,
            "map_w": seed.em_nm * c.omega(rpm),
            "seconds_field": time.monotonic() - start,
            **sizes,
        }
        write(
            folder / "field.json",
            {
                k: None if isinstance(v, float) and not np.isfinite(v) else v
                for k, v in field.items()
            },
        )
    field = read(folder / "field.json")
    require(
        field["control"] == control and all(field[k] == v for k, v in sizes.items()),
        "geometry drift",
    )
    if not field["settled"]:
        return dict(field, valid=False, gate="unresolved", error="not settled")
    if not (folder / "loss.json").exists():
        clock = time.monotonic()
        if cancel():
            raise RuntimeError("paused")
        with np.load(folder / "field.npz") as arrays:
            loss = c.stroke_losses(
                mesh,
                ref,
                angles,
                arrays["currents"] * c.turns_scale(m, w),
                rpm,
                workers=7,
                cache_dir=cache,
                cut_process=req.cut_process,
                cancel=cancel,
                start=warm,
            )
        write(
            folder / "loss.json",
            dict(
                c.loss_summary(loss),
                mechanical_w=c.mechanical_loss(a, req.bearing, rpm).total_w,
                seconds_loss=time.monotonic() - clock,
                cache=key,
                field_sha=field["field_sha"],
            ),
        )
    return c.audit(model, folder)
