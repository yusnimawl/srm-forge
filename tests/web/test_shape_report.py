from fastapi.testclient import TestClient

from srmweb.api import create_app
from srmweb.config import load_settings


def test_shape_report_is_read_only_and_private(tmp_path):
    path = tmp_path / "report.json"
    settings = load_settings(
        {
            "SRMWEB_DB": str(tmp_path / "app.db"),
            "SRMWEB_CACHE_DIR": str(tmp_path / "cache"),
            "SRMWEB_TOKEN": "test",
            "SRMWEB_SHAPE_REPORT": str(path),
        }
    )
    with TestClient(create_app(settings)) as c:
        assert c.get("/api/shape-study").status_code == 401
        assert c.post("/api/login", json={"token": "test"}).status_code == 204
        assert c.get("/api/shape-study").json()["sections"] == []
        path.write_text('{"state":"running","samples":24,"sections":[]}')
        r = c.get("/api/shape-study")
        assert r.json()["state"] == "running"
        assert r.headers["cache-control"] == "no-store"
        assert c.post("/api/shape-study").status_code == 405


def test_shape_report_exposes_only_public_drive_metrics():
    from srmweb.shape_report import ShapeReport

    point = {
        "rpm": 15912,
        "stack_mm": 85,
        "mass_kg": 9.5,
        "bus_v": 355,
        "em_kw": 43.0,
        "covered_kw": 38.25,
        "nominal_shaft_kw": 42.0,
        "peak_a": 169.95,
        "j_rms": 13.0,
        "iron_w": 850.0,
        "ripple": 0.2,
        "torque_nm": [23.0, 27.0, 25.0, 22.0],
        "on_deg": 19.0,
        "off_deg": 51.0,
        "private": "hidden",
    }
    base = {
        "key": "cut",
        "name": "Field cut",
        "geometry": {},
        "od": 182,
        "rotor": 98,
        "mass": 9.3,
        "status": "solved",
        "options": [],
    }
    report = ShapeReport.model_validate({"sections": [base, {**base, "drive": [point]}]})
    assert report.sections[0].drive is None
    assert report.sections[1].drive[0].em_kw == 43.0
    assert "hidden" not in report.model_dump_json()


def test_bike_gate_is_optional_and_exposes_only_the_paired_field_metrics():
    from srmweb.shape_report import ShapeReport

    point = {"shaft_w": 17950, "spread_w": 19, "dc_w": 2600, "iron_w": 100, "mechanical_w": 2,
             "peak_a": 169, "j_rms": 13, "ripple": .31, "rms_ac_nm": 3,
             "mean_error_nm": -21, "torque_nm": [28, 31, 32], "private": "hidden"}
    pair = {"bus_v": 300, "target_w": 30000, "open_slot": point, "field_cut": point}
    assert not ShapeReport().bike_gate
    report = ShapeReport.model_validate({"bike_gate": [pair]})
    assert report.bike_gate[0].open_slot.rms_ac_nm == 3
    assert "hidden" not in report.model_dump_json()
