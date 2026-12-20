from fastapi.testclient import TestClient

from srmweb.api import create_app
from srmweb.config import load_settings


def test_shape_report_is_read_only_and_private(tmp_path):
    path = tmp_path / "report.json"
    settings = load_settings({"SRMWEB_DB":str(tmp_path / "app.db"), "SRMWEB_CACHE_DIR":str(tmp_path/"cache"),
                              "SRMWEB_TOKEN":"test", "SRMWEB_SHAPE_REPORT":str(path)})
    with TestClient(create_app(settings)) as c:
        assert c.get("/api/shape-study").status_code == 401
        assert c.post("/api/login", json={"token":"test"}).status_code == 204
        assert c.get("/api/shape-study").json()["sections"] == []
        path.write_text('{"state":"running","samples":24,"sections":[]}')
        r = c.get("/api/shape-study")
        assert r.json()["state"] == "running"
        assert r.headers["cache-control"] == "no-store"
        assert c.post("/api/shape-study").status_code == 405
