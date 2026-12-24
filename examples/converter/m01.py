"""Bounded Study H converter replay. Raw waveforms stay on the runner."""

import argparse
import csv
import fcntl
import hashlib
import json
import os
import platform
import resource
import subprocess
import time
from pathlib import Path

import numpy as np

from examples.capability.models import monitor
from examples.capability.phase_audit import (
    DATA,
    OUT,
    PITCH,
    TOP,
    _tables,
    at_point,
    load_models,
    read,
    require,
    winding_map,
)
from srmapp.drive.joint import _periodic_interp, corrections

HERE = Path(__file__).resolve().parent
SIL = HERE.parents[1] / "src/srmsil/c"
CFG = read(HERE / "m01.json")
BASE = "2763eb5f38ef9de86b496d0c0da7055e371f8a01"
FIELDS = 31


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def save(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, allow_nan=False, default=lambda x: x.tolist()) + "\n")
    tmp.replace(path)


def compile_worker(dest):
    flags = ["-ffunction-sections", "-Wl,--gc-sections", "-O3", "-I", SIL / "plant", "-I", SIL / "sim"]
    objs = []
    for src in ("sim/srm_converter.c", "plant/srm_plant.c"):
        obj = dest / (Path(src).stem + ".o")
        subprocess.run(["gcc", *flags, "-c", SIL / src, "-o", obj], check=True)
        objs.append(obj)
    worker = dest / "worker"
    subprocess.run(["g++", "-std=c++17", *flags, HERE / "worker.cpp", *objs, "-o", worker], check=True)
    return worker


def inputs():
    require((OUT / "plan").exists(), "missing archived plan")
    (folder,) = (OUT / "coupled").glob("H-7.0-295-18961.8-*/")
    hashes = {
        r["file"]: r["sha256"]
        for r in csv.DictReader((DATA / "high-speed-phase/hashes.csv").read_text().splitlines())
        if float(r["rpm"]) == TOP and r["positions"] == "52"
    }
    require(len(hashes) == 6 and all(sha(folder / k) == v for k, v in hashes.items()), "archive drift")
    (motor,) = [m for m in read(OUT / "motors.json") if m.get("id") == "H-7.0"]
    result = read(folder / "result.json")
    require(result["cache"] == CFG["archive"] and motor["motor_hash"] == CFG["motor"], "identity")
    model = at_point(load_models()["H"], motor, CFG["bus_v"], TOP)
    winding = model.design(motor["mm"])[2]
    require(abs(winding.resistance - motor["resistance"]) < 1e-10, "winding")
    return motor, result, model, winding, dict(np.load(folder / "field.npz")), hashes


def magnetics(model, winding, raw, n=1040):
    z = winding_map(model.raw, model.ref, winding)
    tab = _tables(z, PITCH, z.currents[-1], n + 1)
    angles = raw["angles"]
    w, g, m = corrections(tab, angles, raw["psi"], raw["currents"], raw["l_inc"])

    def interp(values):
        return _periodic_interp(tab.theta[:-1], angles, values, PITCH)

    m = interp(m)
    m = (m + m.transpose(0, 2, 1)) / 2
    b = interp(g) - np.einsum("nij,nj->ni", m, interp(raw["currents"]))
    psi = tab.psi[:-1]
    di = tab.current[1]
    area = np.c_[np.zeros(n), np.cumsum(0.5 * di * (psi[:, 1:] + psi[:, :-1]), axis=1)]
    rows = np.c_[psi, area, interp(w), b, m.reshape(n, 16)]
    require(np.isfinite(rows).all() and n % 4 == 0 and di > 0, "table")
    return rows, di


def payload(c, ctrl, R, table, step_ns, offset, pitches, ideal=False):
    rows, di = table
    n = len(rows)
    m = (rows.shape[1] - 24) // 2
    rates = [c[k] for k in ("pwm_hz", "adc_hz", "control_hz")]
    dt = step_ns * 1e-9
    require(min(rates) > 0 and 0 < dt * max(rates) < 0.1 and 0 <= offset < 1, "clock")
    timing = [
        c["delay_us"] * 1e-6,
        (c["blank_ns"] + c["turn_on_ns"]) * 1e-9,
        c["turn_off_ns"] * 1e-9,
        c["switch_v"],
        c["diode_v"],
    ]
    q = 1.25 * (m - 1) * di / (2 ** c["adc_bits"] - 1)
    cfg = [
        n,
        m,
        di,
        c["rpm"],
        c["bus_v"],
        R,
        ctrl["on_deg"],
        ctrl["off_deg"],
        ctrl["cap_a"],
        3.395012021646716,
        2 * np.pi * 1000 * R,
        *rates,
        dt,
        offset,
        *([0] * 5 if ideal else timing),
        c["encoder_counts"],
        q,
        c["filter_us"] * 1e-6,
        pitches,
    ]
    return np.array(cfg, dtype="d").tobytes() + rows.astype("d").tobytes()


def guard(hold, stop, started):
    h = read(hold)
    require(
        (h["id"], h["revision"], h["base"], h["status"]) == ("M01", 1, BASE, "M01 IN PROGRESS"), "review hold"
    )
    require(time.monotonic() - started < min(9000, h["budget_s"]) and not stop(), "runner paused")


def execute(root, label, worker, data, check):
    check()
    dest = root / (label + ".bin")
    record = root / (label + ".json")
    key = hashlib.sha256(data + (sha(worker) + sha(HERE / "m01.json")).encode()).hexdigest()
    if record.exists():
        r = read(record)
        require(r["key"] == key and sha(dest) == r["sha256"], "checkpoint drift")
        return r
    require(not dest.exists(), "unindexed trace, verify before recovery")
    tmp = dest.with_suffix(".partial")
    start = time.monotonic()
    with (
        tmp.open("wb") as output,
        subprocess.Popen([worker], stdin=subprocess.PIPE, stdout=output, stderr=subprocess.PIPE) as p,
    ):
        try:
            p.stdin.write(data)
            p.stdin.close()
            while p.poll() is None:
                check()
                time.sleep(0.1)
            reason = p.stderr.read().decode().strip()
            if p.returncode and (p.returncode != 4 or reason != "non-positive incremental response"):
                raise RuntimeError(f"{label} failed, partial trace retained: {reason}")
        finally:
            if p.poll() is None:
                p.terminate()
    tmp.replace(dest)
    r = {
        "key": key,
        "stop": reason,
        "seconds": time.monotonic() - start,
        "sha256": sha(dest),
        "rows": dest.stat().st_size // (8 * FIELDS),
        "child_peak_kib": resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
        "platform": platform.platform(),
    }
    save(record, r)
    return r


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["pilot", "refine", "field", "report"])
    parser.add_argument("--root", type=Path, required=True)
    args = parser.parse_args()
    root = args.root
    if args.stage == "report":
        from .report import report

        return report(root)
    started = time.monotonic()
    with (root / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        require(
            sha(HERE / "m01.json") == "985fbfa089a38acb1972fa85c0d7ddad7e8e5ca0b16926ea181aa13f2545841e",
            "M01 configuration drift",
        )
        stop = monitor()

        def check():
            guard(Path(os.environ["HOLD"]), stop, started)
            require(not (root / "pause").exists(), "local pause")

        check()
        motor, result, model, w, raw, hashes = inputs()
        table = magnetics(model, w, raw)
        identity = {
            "config": CFG,
            "control": result["control"],
            "motor": motor,
            "files": hashes,
            "base": BASE,
            "loss": read(next((OUT / "coupled").glob("H-7.0-295-18961.8-*/loss.json"))),
            "table_sha256": hashlib.sha256(table[0].tobytes()).hexdigest(),
            "di_a": table[1],
            "source": {p.name: sha(p) for p in (HERE / "worker.cpp", HERE / "m01.py", HERE / "m01.json")},
        }
        manifest = root / "input.json"
        if manifest.exists():
            require(
                read(manifest) == json.loads(json.dumps(identity, default=lambda x: x.tolist())),
                "run inputs changed",
            )
        else:
            save(manifest, identity)
        table_path = root / "table.npy"
        if not table_path.exists():
            with table_path.with_suffix(".tmp").open("wb") as f:
                np.save(f, table[0])
            table_path.with_suffix(".tmp").replace(table_path)
        require(
            hashlib.sha256(np.load(table_path).tobytes()).hexdigest() == identity["table_sha256"],
            "table drift",
        )
        if args.stage == "field":
            from .field import validate

            return validate(root, model, w, raw, table, check)
        worker = compile_worker(root)
        step, offset, pitches = {"pilot": (100, 0, 4), "refine": (50, 0, 2.25)}[args.stage]
        data = payload(CFG, result["control"], w.resistance, table, step, offset, pitches)
        if args.stage == "refine":
            from .field import trace

            trace(root, "pilot")
        print(execute(root, args.stage, worker, data, check))
        x = np.memmap(root / (args.stage + ".bin"), dtype="d", mode="r").reshape(-1, FIELDS)
        print("observed A", x[:, 3:7].max(0), "last sample s", x[-1, 0])


if __name__ == "__main__":
    main()
