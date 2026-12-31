import py_compile

import pytest
from sil_fixtures import analytic_motor

from srmsil.hil import HilError, build
from srmsil.hil.config import HilModes
from srmsil.scenario import Scenario


def test_hil_identity_ignores_python_cache_but_tracks_build_script(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(build, "HIL_DIR", tmp_path)
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    script = scripts / "hil_modes.py"
    script.write_text("MODE = 1\n", encoding="utf-8")

    controller, motor, scenario, modes = (
        "hysteresis",
        analytic_motor(),
        Scenario(),
        HilModes(),
    )
    clean = build.firmware_hash(controller, motor, scenario, modes)

    py_compile.compile(str(script), doraise=True)
    assert build.firmware_hash(controller, motor, scenario, modes) == clean
    build.check_sources(controller, motor, scenario, modes, clean)

    script.write_text("MODE = 2\n", encoding="utf-8")
    assert build.firmware_hash(controller, motor, scenario, modes) != clean
    with pytest.raises(HilError, match="sources changed since the last Build & Flash"):
        build.check_sources(controller, motor, scenario, modes, clean)
