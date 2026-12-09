import dataclasses
import math
from unittest import mock

import numpy as np
import pytest
from conftest import make_8_6
from test_app_evaluate import _cand, _map, _req

import srmapp.thermal as th
from srmapp.drive.envelope import Envelope
from srmapp.evaluate import evaluate_stage2
from srmapp.sizing.stage1 import stage1
from srmapp.thermal import LossPoint
from srmapp.turns import TurnsChoice, choose_turns
from srmapp.cooling import MissingCoolingData


def _run(monkeypatch, proxy=None, *, powers=(9e3, 6e3, 5e3), feasible=True, ctx_error=None, worsts=None, **kw):
    req = _req()
    stage = stage1(req, make_8_6())
    real = choose_turns
    speeds = np.array([1000.0, 3000.0, 6000.0])

    def choose(*a, **k):
        c = real(*a, **k)
        p = np.array(powers)
        env = Envelope(speeds, p / (speeds * 2 * math.pi / 60), p, np.zeros(3), np.zeros(3), np.ones(3), np.zeros(3),
                       np.zeros(3), np.zeros(3), None, np.zeros(3), np.zeros(3), np.zeros(3))
        ranked = c.scan[:1] if feasible else ()
        if worsts is not None:
            ranked = tuple(dataclasses.replace(p, torque_ratio=w, power_ratio=w) for p, w in zip(c.scan, worsts))
        return TurnsChoice(c.scan[0], feasible, env, c.scan, c.capped, ranked)

    def context(*a, **k):
        if ctx_error is not None:
            raise ctx_error
        seen.append(a[3])
        return "CTX"
    seen = []
    spies = dict(check=mock.Mock(), rate=mock.Mock(), proxy=mock.Mock(side_effect=proxy if isinstance(proxy, BaseException)
                 else None, return_value=proxy if not isinstance(proxy, BaseException) else None))
    monkeypatch.setattr(th, "thermal_context", context)
    monkeypatch.setattr(th, "loss_proxy", spies["proxy"])
    monkeypatch.setattr(th, "check_requirement", spies["check"])
    monkeypatch.setattr(th, "rate_context", spies["rate"])
    with mock.patch("srmapp.evaluate.build_map", return_value=_map(stage)), mock.patch("srmapp.evaluate.choose_turns", choose):
        e = evaluate_stage2(_cand(), req, stage, max_turns=30, **{"thermal": False, **kw})
    spies["windings"] = seen
    return e, spies


def test_em_peak_is_lowest_power_from_base_over_mass(monkeypatch):
    e, s = _run(monkeypatch)
    assert e.em_peak_kw_per_kg == pytest.approx(5.0 / e.mass_kg)
    assert not s["proxy"].called


def test_loss_only_takes_the_worst_speed(monkeypatch):
    proxy = {3000.0: LossPoint(3000, 2, 100, 50, 10), 6000.0: LossPoint(6000, 1, 40, 200, 30)}
    e, s = _run(monkeypatch, proxy, loss_only=True)
    assert e.continuous_loss_w_per_kg == pytest.approx(270 / e.mass_kg)
    assert len(e.loss_points) == 2 and e.feasible and e.rating is None
    assert "not thermally rated" in e.error and "loss only" in e.error
    assert not s["check"].called and not s["rate"].called


def test_loss_only_no_stroke_is_infeasible(monkeypatch):
    e, _ = _run(monkeypatch, {3000.0: LossPoint(3000, 2, 100, 50, 10), 6000.0: None}, loss_only=True)
    assert not e.feasible
    assert "loss only: no stroke reaches the required continuous torque at 6000 rpm" in e.error
    assert math.isnan(e.continuous_loss_w_per_kg)


def test_loss_only_cooling_refusal_is_infeasible(monkeypatch):
    e, _ = _run(monkeypatch, ctx_error=MissingCoolingData("end spray"), loss_only=True)
    assert not e.feasible and "end spray" in e.error


def test_loss_only_skips_proxy_without_em_feasible_winding(monkeypatch):
    e, s = _run(monkeypatch, feasible=False, loss_only=True)
    assert not s["proxy"].called and not e.feasible


def test_loss_only_with_thermal_raises(monkeypatch):
    with pytest.raises(ValueError, match="loss_only needs thermal=False"):
        _run(monkeypatch, thermal=True, loss_only=True)


def test_loss_only_cancel_is_cancelled(monkeypatch):
    e, _ = _run(monkeypatch, InterruptedError(), loss_only=True)
    assert e.status == "cancelled"


def test_loss_only_proxy_error_is_a_failed_evaluation(monkeypatch):
    e, _ = _run(monkeypatch, RuntimeError("boom"), loss_only=True)
    assert e.status == "RuntimeError" and e.error == "boom"


def test_loss_only_uses_the_winding_the_rating_tries_first(monkeypatch):
    from srmapp.cooling import TORQUE_FLOOR
    proxy = {3000.0: LossPoint(3000, 2, 100, 50, 10)}
    _, base = _run(monkeypatch, proxy, loss_only=True)
    e, s = _run(monkeypatch, proxy, worsts=(1.0 + TORQUE_FLOOR / 2, 1.0 + 2 * TORQUE_FLOOR), loss_only=True)
    assert s["windings"] == [e.winding] and e.winding != base["windings"][0]


def test_loss_only_worst_check_is_not_a_loss_point_and_design_line_runs(monkeypatch):
    from srmapp.study import RunKey, design_line
    proxy = {3000.0: LossPoint(3000, 2, 100, 50, 10), 6000.0: LossPoint(6000, 1, 40, 200, 30)}
    e, _ = _run(monkeypatch, proxy, loss_only=True)
    assert e.worst_check is None or hasattr(e.worst_check, "holds")
    line = design_line(e, RunKey(ratio=1.0, cooling="jacket", seed=0), "h", 1.0, req=_req(), margin=1.05, loss_only=True)
    assert line["worst_holds"] is None
