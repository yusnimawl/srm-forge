"""One guarded M03B request. Only detached development artifacts may be written."""

import fcntl
from pathlib import Path

import numpy as np

from .common import CACHE, OUT, batch, digest, read, require, sha, write
from .profile import WORK, verify
from .registration import CASES, check, key


def seal():
    pools = OUT / "pools"
    entry = read(pools / "seal.json")
    require(
        sha(pools / "audit.csv")
        == entry["manifest"]
        == "0a5803267cc355358bb4b511debb2165c6ae9d7cd4613c5bd46655cfbf1cdcf7"
        and entry["plan"]
        == sha(OUT / "pairs/PLAN.md")
        == "49eec2372142868c44e336160dacda775c4b951382fe0470c26837b4526e5154"
        and entry["duty"] == digest(read(OUT / "duty.json"))
        and sha(Path(__file__).with_name("registration.py"))
        == "47bd6fedeb9c843c5950ba612e34328bab6933d3090073ab66e722a3d6a8f5b5",
        "seal",
    )


def next_case(ledger):
    registered = [r for r in ledger["receipts"] if r["task"] == "pairs"]
    i = 0
    for r in registered:
        if r["status"] != "complete":
            continue
        src = CACHE / r["label"] / "point.json"
        require(sha(src) == r["outputs"]["point.json"], "changed point")
        point = read(src)
        require(tuple(point["case"]) == CASES[i], "order")
        check_files(point)
        i += 1
    return i


def check_files(point):
    folder = WORK / "coupled" / point["folder"]
    require(
        all(sha(folder / k) == v for k, v in point["hashes"].items()),
        "changed solution",
    )
    return folder


def budget(ledger, cap):
    used = sum(
        r["seconds"]
        for r in ledger["receipts"]
        if r["task"] == "pairs" and r["status"] != "reserved"
    )
    require(
        0 < cap <= 2200 and used + cap <= 14000 and ledger["spent"] + 3000 <= 21600,
        "study quota",
    )


def grid_error(divisions, rotor, n):
    if divisions % (rotor * n):
        return f"{divisions} band divisions cannot place {n} uniform stations per 1/{rotor} turn"
    return ""


def run(path):
    from srmcore.mesh.settings import resolve_mesh_settings

    ledger = read(CACHE / "ledger.json")
    budget(ledger, ledger["receipts"][-1]["cap"])
    seal()
    i = next_case(ledger)
    case = CASES[i]
    section, bus, rpm, rank, n = case
    data, base, solver = verify()
    check(data)
    motor = data[section + "-7.0"]
    cache = key(data, case)
    folder = WORK / "coupled" / f"{motor['id']}-{bus}-{rpm:g}-{cache[:10]}"
    folder.mkdir(parents=True, exist_ok=True)
    grid = solver.tables(base[section], motor, (360, 80), [1.0, 0.95, 0.9, 0.8])
    screen = solver.point(base[section], motor, bus, rpm, grid)
    controls = [r for r in screen["controls"] if not r.get("rejected")]
    ctrl = controls[rank]
    model = solver.at_point(base[section], motor, bus, rpm)
    angles = np.arange(360) * 2 * np.pi / (360 * motor["rotor"])
    stroke = solver.initial(model, angles, ctrl)
    limits = solver.phase_limits(model, stroke.currents, ctrl["cap_a"])
    req = {"cache": cache, "screen": screen, "control": ctrl}
    if (folder / "request.json").exists():
        require(req == read(folder / "request.json"), "drift")
    else:
        write(folder / "request.json", req)
    divisions = resolve_mesh_settings(model.ref.machine, model.ref.mesh).band_divisions
    unsupported = grid_error(divisions, motor["rotor"], n)
    if unsupported or not limits["current_ok"]:
        result = {
            "gate": "unresolved",
            "error": unsupported or "fast current guard",
            "valid": False,
            "cache": cache,
        }
        write(folder / "result.json", result)
    else:
        result = solver.solve(motor, bus, rpm, workers=7, rank=rank, samples=n)
    require(result["cache"] == cache, "solve identity")
    point = {
        "case": case,
        "cache": cache,
        "folder": folder.name,
        "preflight": limits,
        "hashes": {
            p.name: sha(p)
            for p in sorted(folder.iterdir())
            if p.suffix in (".json", ".npz")
        },
    }
    write(path / "point.json", point)
    print(
        i,
        case,
        result.get("valid"),
        result.get("shaft_w"),
        result.get("error"),
        flush=True,
    )


if __name__ == "__main__":
    with (WORK / "run.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        run(batch())
