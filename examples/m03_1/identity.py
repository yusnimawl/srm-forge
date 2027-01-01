"""Read-only record and map replay. Never infer the winner's winding from Auto."""

import json
import subprocess
from dataclasses import asdict

from .common import (
    BASE,
    M01,
    PIN,
    ROOT,
    D,
    batch,
    digest,
    read,
    require,
    sha,
    write,
)

ID = "22cb25162f06"
LOG = BASE / "runs/bike-full/search.jsonl"
SETUP = LOG.parent / "setups/r15-jacket-winner.srm-setup.json"
CHECK = ROOT / f"docs/validation/coupling/coupling-{ID}.json"


def validate(record, key):
    require(
        record["winding"]["mode"] == "fixed"
        and record["winding"].get("fixed") is not None,
        "Auto reselection",
    )
    fixed = record["winding"]["fixed"]
    require(
        record["geometry"]["machine"]["turns_per_pole"] == fixed["turns"]
        and fixed["paths"] > 0
        and record["limits"]["resolved_a"] > 0
        and digest(record) == key,
        "identity mismatch",
    )
    return record


def refs():
    results = {}
    for revision, name in [(M01, "m01-r63"), (PIN, "m02")]:
        path = D / name
        manifest = path / "manifest.json"
        pinned = subprocess.check_output(
            ["git", "show", revision + ":" + str(manifest.relative_to(ROOT))]
        )
        require(manifest.read_bytes() == pinned, "reference changed")
        m = read(manifest)
        for base, key in [(ROOT, "code"), (path, "artifacts")]:
            require(all(sha(base / k) == v for k, v in m[key].items()), "manifest")
        results[name] = {
            "sha": revision,
            "manifest": sha(manifest),
            "files": len(m["artifacts"]) + len(m["code"]),
        }
    return results


def replay():
    from dataclasses import replace

    import numpy as np

    from examples.coupling_check import read_setup
    from srmapp.case import map_request
    from srmapp.evaluate import (
        END_IMAGE_FACTOR,
        cached_raw_map,
        end_winding_inductance,
        with_end_winding,
    )
    from srmapp.sizing.winding import fixed_winding
    from srmapp.turns import _drive_key, _drive_summary, restack, ripple_limited
    from srmcore.maps.dataset import provenance_hash, read_map

    sources = {}
    for f, expected in [
        (LOG, "254f4411cdc10ab257f5a5bb38969cbbfa4e99e57975a912914b3b0ec1ba5a05"),
        (SETUP, "a0ceb2decb40f282a042d25eb425ded4cb3a37bed5870a11eacb2519a8be7b51"),
        (CHECK, None),
    ]:
        h = sha(f)
        require(not expected or h == expected, "archive changed")
        sources[f.name] = h
    with LOG.open() as f:
        search, rated = [r for r in map(json.loads, f) if r.get("id") == ID]
    doc = read(SETUP)
    c = read_setup(SETUP)
    require(c.winding == "auto" and c.requirements.bus_voltage_v == 300, "winner")
    design, cap, _stage = map_request(c)
    settings = c.search_settings()
    records = []
    for row in (search, rated, read(CHECK)):
        w = row["winding"]
        n = w["turns"]
        geom = row.get("design", rated["design"])
        machine = dict(geom["machine"])
        mat = machine.pop("materials")
        require(
            machine["turns_per_pole"] == (n if "design" in row else 46)
            and mat == doc["materials"],
            "source",
        )
        machine["turns_per_pole"] = n
        require(
            dict(machine, turns_per_pole=46) == doc["geometry"]["machine"], "geometry"
        )
        raw = fixed_winding(
            c.design.machine,
            c.requirements,
            n,
            1,
            w["paths"],
            None,
            settings.j_peak,
            settings.peak_cap,
        )
        record = {
            "geometry": {"machine": machine, "mesh": geom["mesh"]},
            "materials": mat,
            "winding": {
                "mode": "fixed",
                "fixed": {
                    "turns": n,
                    "paths": w["paths"],
                    "strands": w.get("strands", 1),
                    "wire": None,
                },
                "connection": "series per phase",
                "polarity": "unrecorded",
            },
            "limits": {
                "resolved_a": w["current_a"],
                "setup": doc["winding"],
                "device_a": doc["drive"]["phase_current_a"],
            },
            "duty": doc["requirements"],
            "converter": doc["drive"],
            "control": "historical selection, exact waveform not in saved setup",
            "app": row.get("srmapp_version", row.get("srmapp")),
            "core": row.get("srmcore_version", row.get("srmcore")),
        }
        folder, tag = {
            47: ("cache-search", "4012b6f7f64e5dfb"),
            46: ("cache-search", "425caff6bcaa6a5b"),
            60: ("cache-coupling", "18ebcb8ca5d2b325"),
        }[n]
        src = BASE / folder / ("map_" + tag + ".h5")
        field, meta = read_map(src)
        require(
            field.complete and not field.filled.any() and provenance_hash(meta) == tag,
            "map identity",
        )
        mapped = meta["design"]["machine"]
        require(
            dict(mapped, turns_per_pole=n, stack_length=machine["stack_length"])
            == dict(machine, materials=mat),
            "map geometry",
        )
        record["map"] = {
            "candidate_cache": tag,
            "sha256": sha(src),
            "ceiling_a": float(field.currents[-1]),
            "reference_turns": mapped["turns_per_pole"],
            "stack_m": mapped["stack_length"],
        }
        if n == 60:
            m = design.machine
            corrected = with_end_winding(
                field, end_winding_inductance(m, image_factor=END_IMAGE_FACTOR)
            )
            (resolved,) = ripple_limited([raw], corrected, m, c.requirements)
            require(
                abs(resolved.current - w["current_a"]) < 1e-7
                and abs(raw.resistance - w["resistance_ohm"]) < 1e-8,
                "coupled winding",
            )
        else:
            require(
                abs(2e7 * raw.copper_area * raw.paths - w["current_a"]) < 1e-7,
                "density",
            )
        m = design.machine
        src_machine = m.model_copy(update={"stack_length": mapped["stack_length"]})
        corrected = with_end_winding(
            restack(field, src_machine, m),
            end_winding_inductance(m, image_factor=END_IMAGE_FACTOR),
        )
        frozen = replace(raw, current=w["current_a"])
        band = np.array([c.requirements.base_speed_rpm, c.requirements.max_speed_rpm])
        values = _drive_summary(
            corrected,
            m,
            c.requirements.bus_voltage_v,
            band,
            _drive_key(m, frozen, settings.j_limit),
        )
        summary = {
            k: np.asarray(v).tolist()
            for k, v in zip(
                ["rpm", "em_nm", "em_w", "rms_a", "single_nm"], values, strict=True
            )
        }
        key = digest(record)
        validate(json.loads(json.dumps(record)), key)
        records.append(
            {
                "kind": row.get("kind", "coupling"),
                "id": key,
                "record": record,
                "fixed_replay": summary,
                "current_version_fixed": asdict(raw),
                "archived_resistance_ohm": w.get("resistance_ohm"),
                "density_20_limit_a": 2e7 * raw.copper_area * raw.paths,
                "run_hash": row.get("run_hash"),
            }
        )
    write(batch() / "fixed.json", records)
    auto = {}
    for name in ("cache-bike", "cache-coupling", "cache-bike-studies"):
        cache = BASE / name
        result = cached_raw_map(design, cap, cache_dir=cache)
        if result is None:
            auto[name] = "no matching map"
            continue
        auto[name] = {
            "map": result.design_hash,
            "selection": "Auto requested by winner. Unrestricted current-version reranking quarantined after guard stops.",
        }
        break
    return {
        "id": ID,
        "source_sha256": sources,
        "records": records,
        "setup": doc["winding"],
        "auto": auto,
        "map_current_a": cap,
    }


if __name__ == "__main__":
    path = batch()
    refs_ok = refs()
    write(path / "references.json", refs_ok)
    doc = replay()
    write(path / "identity.json", doc)
    print(doc["auto"], flush=True)
