"""Small synthetic circuits only. No archive, mesh or bike run."""

import json
import shutil
import subprocess
import time
from pathlib import Path

import numpy as np
import pytest

from examples.converter.field import local, trace
from examples.converter.m01 import (
    BASE,
    CFG,
    FIELDS,
    SIL,
    compile_worker,
    guard,
    payload,
    save,
)
from examples.converter.report import paths, square, summarize


@pytest.fixture(scope="module")
def worker(tmp_path_factory):
    if not (shutil.which("gcc") and shutil.which("g++")):
        pytest.skip("native SIL toolchain unavailable")
    return compile_worker(tmp_path_factory.mktemp("bridge"))


def synthetic(mutual=0.0):
    # 1 mH self, constant mutual, zero torque. Grid covers 500 A.
    rows = np.zeros((4, 28))
    rows[:, :4] = [0, 0.5, 0, 125]
    rows[:, 4:8] = 1
    rows[:, 12:] = (mutual * (1 - np.eye(4))).ravel()
    return rows, 500.0


def simulate(worker, **kw):
    c = {**CFG, **kw.pop("changes", {})}
    ctrl = kw.pop("control", {"on_deg": 0, "off_deg": 60, "cap_a": 125.29})
    data = payload(c, ctrl, 0, kw.pop("table", synthetic()), 100, 0, kw.pop("pitches", 0.37), **kw)
    result = subprocess.run([worker], input=data, check=True, capture_output=True)
    return np.frombuffer(result.stdout, dtype="d").reshape(-1, FIELDS)


def test_signed_rails_and_device_paths(worker, tmp_path):
    # Independently enumerate all four bridge combinations, including the
    # upper-only path unused by soft chopping.
    src = tmp_path / "rails.c"
    src.write_text("""
#include <stdio.h>
#include "srm_sim.h"
int main(void){
    srm_sim_config_t cfg={0};
    cfg.bus_voltage=295; cfg.v_switch=cfg.v_diode=1;
    cfg.dt=1e-7; cfg.n_phases=1;
    srm_conv_t bridge;
    srm_conv_init(&bridge,&cfg);
    for(int code=0;code<4;code++){
        srm_conv_set_direct(&bridge,0,code/2,code%2);
        srm_conv_step(&bridge,0);
        printf("%g ",srm_conv_voltage(&bridge,0,1));
    }
}
""")
    exe = tmp_path / "rails"
    subprocess.run(
        [
            "gcc",
            "-I",
            SIL / "sim",
            "-I",
            SIL / "plant",
            src,
            worker.parent / "srm_plant.o",
            worker.parent / "srm_converter.o",
            "-Wl,--gc-sections",
            "-lm",
            "-o",
            exe,
        ],
        check=True,
    )
    assert subprocess.check_output([exe]).split() == [b"-297", b"-2", b"-2", b"293"]
    sign, dev = paths(np.arange(4))
    assert sign.tolist() == [-1, 0, 0, 1]
    assert dev["to_positive"].tolist() == [1, 0, 1, 0]
    assert dev["from_negative"].tolist() == [1, 1, 0, 0]
    assert np.all(sum(dev.values()) == 2)


def test_clock_delay_signed_coupling_and_no_clamp(worker):
    x = simulate(worker, table=synthetic(-0.0001), changes={"adc_hz": 12500, "control_hz": 10000})
    # ISR first at 50 us plus 50 us latency, ADC at 40 then 120 us.
    assert np.argmax(x[:, 23] > 0) == 1000
    assert np.argmax(x[:, 27] > 0) == 1006
    assert np.argmax(x[:, 15] > 0) == 1200
    assert x[1200, 3] == pytest.approx(293 * 19.4e-6 / 0.0007)
    assert not np.array_equal(x[:, 23], x[:, 27])
    assert np.all(x[1006:, 27:31] == 3)
    x = simulate(
        worker, table=synthetic(-0.00027), pitches=1.3, control={"on_deg": 0, "off_deg": 60, "cap_a": 10}
    )
    assert x[:, 3].max() > 10
    assert set(x[:, 27]) == {0, 1, 3}
    assert np.all(x[:, 11] == np.choose(x[:, 27].astype(int), [-297, -2, -2, 293]))
    edges = np.flatnonzero(np.diff(x[:, 23]) < 0) + 1
    k = edges[0]
    assert x[k + 1, 27] == 3 and x[k + 2, 27] == 1
    ideal = simulate(worker, pitches=0.8, ideal=True, control={"on_deg": 0, "off_deg": 60, "cap_a": 10})
    assert np.array_equal(ideal[:, 23:27], ideal[:, 27:31])


@pytest.mark.parametrize("on,off,start,end", [(17.5, 289 / 6, 285, 109), (110 / 6, 304 / 6, 290, 124)])
def test_wrapping_windows_on_all_phases(worker, on, off, start, end):
    for j in range(4):
        for edge in [on, off]:
            for delta in [-1e-6, 1e-6]:
                angle = 15 * j + edge + delta
                electrical = (6 * angle - 90 * j + 180) % 360
                assert (on <= (angle - 15 * j) % 60 < off) == (electrical >= start or electrical < end)
    # Run a synthetic inductor at 10,000 rpm, one ISR every 0.6 mechanical degrees.
    x = simulate(
        worker,
        control={"on_deg": on, "off_deg": off, "cap_a": 20},
        pitches=1.2,
        changes={"rpm": 10000, "control_hz": 100000, "encoder_counts": 0, "delay_us": 0},
    )
    ticks = x[50::100]
    phase = (ticks[:, 0, None] * 60000 - 15 * np.arange(4)) % 60
    assert np.array_equal(ticks[:, 19:23] >= 0, (phase >= on) & (phase < off))
    assert x[:, 3:7].min() == 0
    assert np.any((x[:, 3:7] > 0) & (x[:, 27:31] == 0))
    assert np.any((x[8000:, 3:7] == 0) & (x[8000:, 27:31] == 0))


def test_endpoint_work_and_full_window_rms(worker):
    x = simulate(worker, ideal=True)
    ledger, ph, dev = summarize(x, 100, {"motor": {"paths": 1, "area_mm2": 1, "resistance": 0}})
    assert square(0, 3) == 3
    assert ledger["stored_rate_w"] == pytest.approx(ledger["link_w"])
    assert abs(ledger["conversion_error_w"]) < 1e-8
    assert len(dev) == 16 and len(ph) == 4
    assert dev[0]["fraction"] < 1
    psi, jac, area = local(synthetic(), 0, x[-1, 3:7])
    assert np.allclose(psi, x[-1, 7:11])
    assert np.allclose(jac, np.eye(4) * 0.001)
    assert area == pytest.approx(x[-1, 2])


def test_review_guard_and_trace_integrity(tmp_path):
    f = tmp_path / "state.json"
    save(f, {"id": "M01", "revision": 1, "base": BASE, "status": "AWAITING OWNER REVIEW", "budget_s": 9000})
    with pytest.raises(ValueError, match="review hold"):
        guard(f, lambda: False, time.monotonic())
    save(tmp_path / "pilot.json", {"sha256": "wrong"})
    (tmp_path / "pilot.bin").write_bytes(bytes(FIELDS * 8))
    with pytest.raises(ValueError, match="unexpected trace"):
        trace(tmp_path, "pilot")


def test_public_frozen_state_regression():
    dest = Path("docs/validation/drive-lab/feasibility/m01")
    result = json.loads((dest / "result.json").read_text())
    assert result["shaft_w"] is None and result["validity"] == "miss"
    for row in result["startup"]:
        assert row["first_nonpositive_us"] == pytest.approx(1144.1)
        assert abs(row["circuit_error_w"]) < CFG["checks"]["energy_w"]
    for p in result["field"]["probes"]:
        for k in ("local", "fine", "fe"):
            assert np.linalg.eigvalsh(p[k]["incremental_uh"])[0] == pytest.approx(p[k]["min_uh"])
        assert (
            np.max(abs(np.subtract(p["local"]["wb_turn"], p["fe"]["wb_turn"])))
            > CFG["checks"]["flux_wb_turn"]
        )
    assert p["label"] == "frozen_neighbor"
    assert p["local"]["min_uh"] < 0 < p["fe"]["min_uh"]


def test_future_clock_fields_are_independent():
    # Verify the interface without running any frequency comparison.
    for pwm in [20000, 30000, 40000, 60000, 80000, 100000]:
        c = {**CFG, "pwm_hz": pwm, "adc_hz": 25000, "control_hz": 12500}
        data = payload(c, {"on_deg": 0, "off_deg": 60, "cap_a": 1}, 0, synthetic(), 50, 0, 1)
        assert np.frombuffer(data, dtype="d")[11:14].tolist() == [pwm, 25000, 12500]
    assert [CFG[k] for k in ("pwm_hz", "adc_hz", "control_hz")] == [20000] * 3


def test_checkpoint_resume_and_tamper(worker, tmp_path):
    from examples.converter.m01 import execute

    data = payload(CFG, {"on_deg": 0, "off_deg": 60, "cap_a": 1}, 0, synthetic(), 100, 0, 0.1)
    first = execute(tmp_path, "example", worker, data, lambda: None)
    assert first == execute(tmp_path, "example", worker, data, lambda: None)
    with pytest.raises(ValueError, match="checkpoint drift"):
        execute(tmp_path, "example", worker, data + b"x", lambda: None)
