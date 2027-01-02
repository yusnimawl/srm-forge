from dataclasses import replace

import pytest

from examples.m03_1.audit import preset
from examples.m03_1.common import read, table
from examples.m03_1.r2.cost import DEST, preflight
from examples.m03_1.r2.register import factor, verify_pools
from examples.m03_1.r2.select import selection


def test_registered_ids():
    reserved = verify_pools()
    rows = table(DEST / "intervals.csv")
    assert len(rows) == 200 and sum(r["overlap"] == "True" for r in rows) == 115
    items = read(DEST / "requests.json")
    assert [x["id"] for x in items] == [
        r["id"] for group in selection(rows) for r in group
    ]
    assert len({r["parent"] for r in items}) == len(items)
    assert all(
        r["parent"] not in reserved and r["variant"] not in reserved for r in items
    )


def test_margin_override():
    _, cfg = preset(295)
    for x in (
        cfg,
        replace(cfg, margin=1.6),
        replace(cfg, stack_target_override=1.04),
        replace(cfg, stack_solve=False),
    ):
        assert factor(x) == x.stack_target


def test_no_reset_or_overspend():
    rows = (
        [{"task": "pairs", "seconds": 4034.21}]
        + [{"task": "audit", "seconds": 0}] * 23
        + [{"task": "audit", "seconds": 1254.413, "label": "batch-024-reduce"}]
    )
    data = {"receipts": rows, "spent": 5288.623}
    preflight(data, "r2.field", 2200)
    with pytest.raises(ValueError):
        preflight(data, "r2.field", 2201)
    rows.append({"task": "r2.field", "seconds": 8000})
    with pytest.raises(ValueError):
        preflight(data, "r2.field", 2000)
    with pytest.raises(ValueError):
        preflight({"receipts": rows, "spent": 18600}, "r2.field", 1)


def test_band_and_count_cache_isolation(tmp_path):
    from examples.m03_1.common import write
    from examples.m03_1.r2.solve import identify, resume
    from srmcore.model.design import Design

    ref = Design.model_validate(read(DEST / "requests.json")[0]["design"])
    mesh = ref.mesh.model_copy(update={"airgap_circumferential_divisions": 3120})
    fine = ref.model_copy(update={"mesh": mesh})
    keys = [
        identify({}, r, {}, n, 295, 14851.2)
        for r, n in [(ref, 52), (fine, 52), (fine, 104)]
    ]
    assert len(set(keys)) == 3
    resume(tmp_path, {"key": keys[0]})
    resume(tmp_path, {"key": keys[0]})
    with pytest.raises(ValueError, match="case change"):
        resume(tmp_path, {"key": keys[1]})
    (tmp_path / "field.npz").write_bytes(b"incomplete")
    write(tmp_path / "field.json", {"cache": keys[0], "field_sha": "mismatch"})
    with pytest.raises(ValueError, match="corrupt field"):
        resume(tmp_path, {"key": keys[0]})


def test_line_reservations():
    from examples.m03_1.r2.limits import validate_task

    rows = [
        {"task": "r2.field", "experiment": "d0", "seconds": 6000, "status": "stopped"}
    ]
    validate_task(rows, "f104", 2200)
    with pytest.raises(ValueError):
        validate_task(rows, "d1", 201)
    rows[0]["status"] = "complete"
    with pytest.raises(ValueError):
        validate_task(rows, "d0", 150)


def test_parent_vs_child():
    rows = table(DEST / "development/points.csv")
    assert len(rows) == 10 and len({r["parent"] for r in rows}) == 8
    changes = set()
    for r in rows:
        assert r["stage1"] == "True" and float(r["variant_kg"]) <= 7
        if r["terminal"] == "screen reject":
            assert r["shortened"] == "True"
            changes.add(r["parent"])
        else:
            assert r["shortened"] == "False"
        if r["valid"] == "True":
            assert (
                r["gate"] == "miss"
                and float(r["j_a_mm2"]) <= 20
                and float(r["spread_w"]) <= 50
            )
            assert float(r["rpm"]) == 14851.2 and r["hit"] == "True"
        elif r["settled"] == "True":
            assert r["reason"] == "current" and float(r["j_a_mm2"]) > 20
    assert len(changes) == 5
    assert len([r for r in rows if r["valid"] == "True"]) == 2


def test_diagnostics_are_not_production_ids():
    rows = table(DEST / "development/diagnostics.csv")
    assert len(rows) == 120 and not any(r["production_id"] for r in rows)
    assert all(r["identity"] == "unresolved" for r in rows)


def test_field_cut_nesting_and_unchanged_motor():
    from examples.m03_1.common import digest
    from examples.m03_1.r2.band import refinement
    from srmcore.model.design import Design

    data = read(DEST / "resolution/sources.json")
    rows = table(DEST / "resolution/sensitivity.csv")
    assert [(r["band"], r["stations"]) for r in rows] == [
        ("1560", "52"),
        ("3120", "52"),
        ("3120", "104"),
    ]
    assert len({r["key"] for r in rows}) == 3
    assert len({r["command"] for r in rows}) == 1
    for r in rows[1:]:
        a = data["f" + r["stations"]]
        old = Design.model_validate(a["preflight"]["old_ref"])
        target = refinement(old, int(r["stations"]))
        assert target.model_dump(mode="json") == a["identity"]["ref"]
        assert digest(a["identity"]["command"]) == r["command"]
        assert r["key"] == a["identity"]["key"]
        assert a["evidence"]["data"]["valid"] and float(r["spread_w"]) < 50
        assert float(r["change_w"]) == pytest.approx(
            float(r["shaft_w"]) - float(rows[rows.index(r) - 1]["shaft_w"])
        )
        with pytest.raises(ValueError, match="uniform stations"):
            refinement(old, 103)


def test_shared_ledger_excludes_double_charges():
    rows = table(DEST / "cost.csv")
    assert all(
        a["label"] == b["label"] and float(a["seconds"]) == float(b["seconds"])
        for a, b in zip(rows[:25], table(DEST.parent / "cost.csv"), strict=True)
    )
    total = field = 0.0
    for r in rows:
        assert total == pytest.approx(float(r["base"]), abs=1e-6)
        if r["task"] in ("r2.field", "pairs"):
            assert float(r["cap"]) <= 2200 and field + float(r["cap"]) <= 14000
            assert total + float(r["cap"]) <= 18600
            field += float(r["seconds"])
        total += float(r["seconds"])
    assert total <= 21600 and field <= 14000


def test_development_cache_and_wire_provenance():
    links = table(DEST / "resolution/verification.csv")
    raw = read(DEST / "development/provenance.json")
    assert len(links) == len(raw) == 10
    for link in links:
        x = raw[link["task"]]
        assert link["case"] == x["point"]["key"] == x["binding"]["key"]
        assert link["variant"] == x["binding"]["motor"]["id"]
        assert (link["map"] == link["field_ref"]) == (
            float(link["mm_roundtrip_delta_m"]) == 0
        )
        if link["valid"] == "True":
            assert link["map"] == link["field_ref"]
