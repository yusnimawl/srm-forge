"""Shared helpers of the stage-2 goal tests: the synthetic 8/6 map with an incremental inductance, a winding scan
made once per (stack, requirements), and a stand-in for the coupled stroke that scales the uncoupled stroke by a
known coupling factor (no field solve)."""
import dataclasses
from types import SimpleNamespace
from unittest import mock

import numpy as np
from conftest import make_8_6
from map_fixtures import inductance, synthetic_map

from srmapp import goals as gl
from srmapp.evaluate import evaluate_stage2
from srmapp.requirements import Requirements
from srmapp.sizing.generator import Candidate
from srmapp.sizing.stage1 import stage1
from srmapp.turns import choose_turns
from srmcore.model.design import Design, MeshSettings


GOALS1 = gl.GoalSettings(stacks=1)
MAX_TURNS = 6


def make_req(**kw):
    values = dict(peak_power_w=1000.0, peak_torque_nm=3.2, base_speed_rpm=3000.0, max_speed_rpm=6000.0)
    values.update(kw)
    return Requirements(**values)


def candidate():
    return Candidate("c0", Design(machine=make_8_6(), mesh=MeshSettings(preset="screening")))


def fake_coupled(factor=0.0, ripple_factor=1.0, unsettled=False, error=None, calls=None, fails=None):
    """A stand-in for `coupled_on_map`: the uncoupled stroke with its torque times 1 + factor. `error` is raised
    on every stack, or only on the stacks of the machines for which `fails(machine)` is true."""
    def coupled(wm, m, bus, r, limit, rpm, t, solve, angles, *, allowance, max_passes, continuous=True):
        if calls is not None:
            calls.append((m.stack_length, rpm))
        if error is not None and (fails is None or fails(m)):
            raise error
        u = gl.uncoupled_on_map(wm, m, bus, r, limit, rpm, t, angles, allowance=allowance, continuous=continuous)
        return SimpleNamespace(torque_uncoupled_nm=u.torque_nm, ripple_uncoupled=u.ripple,
                               torque_coupled_nm=u.torque_nm * (1 + factor), ripple_coupled=u.ripple * ripple_factor,
                               coupling_rel=factor, passes=2, last_change=0.001, unsettled=unsettled)
    return coupled


SCANS = {}


def scan_once(result, machine, req, **kw):
    """The winding scan, once per (stack, requirements, single-pulse switch): the goal tests vary only the coupled
    stand-in."""
    key = (machine.stack_length, req.model_dump_json(), kw.get("continuous", True))
    if key not in SCANS:
        SCANS[key] = choose_turns(result, machine, req, **kw)
    return SCANS[key]


def raw_map(stage):
    """The synthetic map with an incremental inductance on the excited column (the ripple rule needs one)."""
    r = synthetic_map(n_angles=24, currents=np.linspace(0.0, stage.i_map, 9))
    l_inc = np.full(r.l_inc.shape, np.nan)
    l_inc[..., r.circuits.index(r.excited)] = inductance(r.angles)[:, None] + 0 * r.currents[None, :]
    return dataclasses.replace(r, l_inc=l_inc)


def run_eval(req, **kw):
    stage = stage1(req, make_8_6())
    raw = raw_map(stage)
    with mock.patch("srmapp.evaluate.build_map", return_value=raw), mock.patch("srmapp.evaluate.choose_turns", scan_once):
        return evaluate_stage2(candidate(), req, stage, max_turns=MAX_TURNS, thermal=False, margin=1.0, **kw)


def evaluate_with(req=None, goals=GOALS1, **fake):
    with mock.patch("srmapp.goals.coupled_on_map", side_effect=fake_coupled(**fake)):
        return run_eval(req or make_req(), goals=goals, coupled_solve=lambda *a: None)
