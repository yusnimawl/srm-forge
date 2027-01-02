"""Change the all-phase FE band only. Never rebuild or relabel the original phase map."""

from srmcore.mesh.settings import resolve_mesh_settings
from srmcore.model.validator import require_valid

from ..common import CACHE, OUT, D, digest, read, require, table
from ..profile import source
from ..registration import NOMINAL
from .series import completed


def refinement(ref, n):
    mesh = ref.mesh.model_copy(update={"airgap_circumferential_divisions": 3120})
    alt = ref.model_copy(update={"mesh": mesh})
    require_valid(alt)
    m = ref.machine
    old = resolve_mesh_settings(m, ref.mesh)
    new = resolve_mesh_settings(m, alt.mesh)
    require(
        (m.n_stator_poles, m.n_rotor_poles, m.n_phases) == (8, 6, 4)
        and old.band_divisions == 1560
        and new.band_divisions == 3120
        and n in (52, 104)
        and n % 4 == 0
        and 3120 % (6 * n) == 0,
        "uniform stations",
    )
    return alt


def prior52(ledger):
    require("f52" in completed(ledger), "52 first")
    r = next(
        x
        for x in ledger["receipts"]
        if x.get("experiment") == "f52" and x["status"] == "complete"
    )
    point = read(CACHE / r["label"] / "point.json")
    result = point["data"]
    require(
        result["settled"]
        and result["valid"]
        and result["gate"] != "unresolved"
        and result["spread_w"] <= 50
        and result["band"] == 3120
        and result["count"] == 52,
        "52 unsupported",
    )
    return r["seconds"]


def prepare(task, archive):
    data, base, solver = archive
    motor = data["F-7.0"]
    n = int(task[1:])
    old = next(
        r
        for r in table(D / "coupled.csv")
        if r["id"] == "F-7.0" and float(r["rpm"]) == NOMINAL and r["bus"] == "295"
    )
    root = source(old)
    field = read(root / "field.json")
    control = field["control"]
    require(
        control == read(root / "request.json")["control"]
        and old["count"] == "52"
        and field["settled"]
        and read(root / "result.json")["valid"]
        and digest(motor) == read(OUT / "pairs/prior.json")["registered"]["F-7.0"],
        "F control",
    )
    model = solver.at_point(base["F"], motor, 295, NOMINAL)
    ref = refinement(model.ref, n)
    ledger = read(CACHE / "ledger.json")
    seconds = 3 * float(old["seconds"]) if n == 52 else 2.35 * prior52(ledger)
    require(seconds < ledger["receipts"][-1]["cap"], "forecast")
    stats = {
        "source": old["cache"],
        "old_ref": model.ref.model_dump(mode="json"),
        "forecast_s": seconds,
        "baseline_w": float(old["field_shaft_w"]),
        "map_w": float(old["map_em_w"]),
        "incr": 3120 // (6 * n),
    }
    if n == 52:
        mesh = solver.build_machine_mesh(model.ref)
        stats.update(
            stator_triangles=len(mesh.stator.triangles),
            rotor_triangles=len(mesh.rotor.triangles),
        )
    return model, motor, control, ref, n, stats
