"""Instrument a disposable copy of both targets. No upload or device I/O."""

import argparse
import os
import shutil
import subprocess
from pathlib import Path
from unittest.mock import patch

from srmsil.hil import build
from srmsil.hil.config import HilModes, check_encoder_rate
from srmsil.scenario import Scenario, SensorSettings

HERE = Path(__file__).parent
ROOT = HERE.parents[2]


def edit(p, changes):
    s = p.read_text()
    for a, b in changes:
        if s.count(a) != 1:
            raise ValueError(f"source drift in {p}: {a}")
        s = s.replace(a, b)
    p.write_text(s)


def stage(dest):
    paths = (
        subprocess.check_output(["git", "ls-files", "-z", "hil"], cwd=ROOT)
        .decode()
        .split("\0")
    )
    for path in filter(None, paths):
        p = dest / path
        p.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / path, p)
    src = dest / "hil/controller"
    for name in ("timing.c", "timing.h", "compare.c", "compare.h"):
        shutil.copyfile(HERE / name, src / name)
    for name, changes in [
        ("pos_encoder.c", [("index_seen = true;", "index_seen = true; obs_index();")]),
        (
            "srm_hal_stm32.c",
            [
                ("    enc_start();", "    obs_start(); enc_start();"),
                (
                    "    w_exec += exec;",
                    "    obs_sample(t_trigger,t0,exec,src); w_exec += exec;",
                ),
                ("    *flag = true;", "    obs_stop(); *flag = true;"),
                ("void drv_stop(void)\n{", "void drv_stop(void)\n{\n    obs_stop();"),
            ],
        ),
    ]:
        edit(
            src / name,
            [
                (
                    '#include "hil_config.h"',
                    '#include "hil_config.h"\n#include "timing.h"',
                ),
                *changes,
            ],
        )
    for file, marker, tag, stamp in [
        ("encoder.cpp", "        put(e.state);", "encoder", "GPT2_CNT, e.tick"),
        ("gates.cpp", "        if (!g_selftest) emu_edge_push", "gate", "GPT2_CNT, t"),
    ]:
        edit(
            dest / "hil/emulator" / file,
            [
                (
                    '#include "emu.h"',
                    f'#include "emu.h"\nvolatile uint32_t {tag}_count, {tag}_stamps[256][2];',
                ),
                (
                    marker,
                    f"        const uint32_t pos = {tag}_count++ & 255u;\n        {tag}_stamps[pos][0] = {stamp.split(', ')[0]};\n        {tag}_stamps[pos][1] = {stamp.split(', ')[1]};\n"
                    + marker,
                ),
            ],
        )
    (dest / "src/srmsil").mkdir(parents=True)
    shutil.copytree(ROOT / "src/srmsil/c", dest / "src/srmsil/c")


def compile_only(dest, runtime):
    from sil_fixtures import analytic_motor

    dest = dest.resolve()
    dest.mkdir(exist_ok=False)
    stage(dest)
    modes = HilModes()
    sc = Scenario(sensors=SensorSettings(encoder_cpr=1024))
    check_encoder_rate(sc.sensors.encoder_cpr, 18961.8)
    gen = dest / "generated"
    with patch.object(build, "HIL_DIR", dest / "hil"):
        dirs, key = build._stage("hysteresis", analytic_motor(), sc, modes, gen)
    env = {
        **os.environ,
        "PLATFORMIO_CORE_DIR": str(runtime / "core"),
        "PLATFORMIO_BUILD_CACHE_DIR": str(dest / "cache"),
        "SRM_HIL_GEN_DIR": str(gen),
        "SRM_CTRL_DIR": os.pathsep.join(map(str, dirs)),
        "SRM_HIL_MODES": modes.env_string,
        "SRM_HIL_FIRMWARE_HASH": key[:8],
    }
    subprocess.run(
        [
            runtime / "bin/pio",
            "run",
            "-j",
            "1",
            "-d",
            dest / "hil",
            "-e",
            "controller",
            "-e",
            "emulator",
        ],
        env=env,
        check=True,
        timeout=900,
    )
    print("Observer build", key[:8])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("dest", type=Path)
    parser.add_argument("--runtime", type=Path, default=build.RUNTIME)
    args = parser.parse_args()
    compile_only(args.dest, args.runtime.resolve())
