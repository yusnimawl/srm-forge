# Stack-Length Solve in the Bike Search Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The bike search compares laminations, not sampled stack lengths: each candidate lamination gets the shortest stack whose EM envelope meets the required peak power with the search margins, within the length limit, and the designs are ranked by kW/kg at that stack.

**Architecture:** A candidate is sampled with its stack at the top of the allowed range, so stage 1 and the map see the most favourable length. Stage 2 builds the 2D map once (per unit depth), then a new `srmapp.stack.solve_stack` searches the stack length. Each step restacks the map exactly (`turns.restack`), adds the end winding of that stack, and runs the full winding scan (`choose_turns`). The evaluation then continues on the solved stack with the scan it already has. The mode is `SearchSettings.stack_solve` (default off), set only by the bike spec files.

**Tech Stack:** Python 3.12, numpy, pydantic, pytest with the map and the winding scan mocked. No new dependency.

**Spec:** Owner request of 2026-11-30 ("fix before the full search"; compare laminations; the power requirement is a floor). Evidence: `runs/bike-smoke-loss/search.jsonl`, `runs/bike-smoke-loss2/search.jsonl`, `docs/bike-v1-gates-results.md` (section "Loss-only search"), `docs/bike-search.md`, `docs/winding-scan-profile.md`.

## Global Constraints

- The default search (`SearchSettings()`), the web app and srmweb keep their numbers and behaviour exactly. `stack_solve` defaults to False. No `Evaluation` field is added, so `EvaluationOut` and `tests/web/test_web_results.py::test_response_models_keep_every_engine_field` do not change.
- Correctness over speed: every stack step runs the full winding scan on the exactly restacked map. No reduced scan, no interpolated envelope.
- Layering: `srmapp` never imports `srmweb` (`tests/app/test_app_layering.py`).
- Versions: srmapp 0.15.1 to 0.16.0 (`src/srmapp/__init__.py`). srmcore 0.8.0, srmweb and `web/` stay.
- Worktree runs: `PYTHONPATH=src /home/server/srm-forge/.venv/bin/python -m pytest ...`. Scripts that build maps need `if __name__ == "__main__":`.
- No new test builds a map, a mesh or a stroke. Per task run only the named test files. Before the PR run `pytest -m "not slow" --ignore=tests/app` and the four app files this plan touches.
- Comments describe the code as it is. Docs follow `docs/writing-plan.md`. Owner text uses plain names, at most 5 lines per section, and states accuracy against the 10 to 15 % target.

## What exists (verified in the code, 2026-11-30)

| Item | Where | Depends on the stack length |
|---|---|---|
| Stack sampled uniformly in [0.25, 1.2] x OD, top capped at `max_length_m` | `sizing/generator.py:42-46` | it is the stack |
| Map I_max (`max_mmf`), winding list, coil area | `sizing/winding.py:113`, `estimates.coil_side_area` | no |
| 2D map per unit depth; exact rescale | `turns.py:32-49` (`rescale_stack`, `restack`) | psi, torque, L_inc scale by k |
| End-winding inductance | `srmcore/maps/end_winding.py:60` (overhang separation `stack_length + build`) | weakly |
| Winding resistance, copper mass | `estimates.mean_turn_length` (`estimates.py:64`: 2 x stack + fixed end part) | affine |
| Iron mass | `estimates.py:97-98` | linear |
| Stage-1 torque upper bound | `stage1.py:28` (pole area x stack) | linear |
| Total length, bending span | `estimates.py:104`, `mechanical.py:120`, `limits.py:62-76` | stack + fixed ends; bending falls with the stack |
| Rotor stress, iron frequency, bearing speed | `limits.py` | no |
| Winding scan cost (bike, density mode, 1000 windings, 8 workers) | measured below | 403 to 446 s per scan |

Smoke runs (verified from the two `search.jsonl` files): 10 designs evaluated, 1 feasible (8/6, OD 199 mm, stack 123 mm, 21.0 kg). In the second run stage 1 rejected 22 of 30 sampled candidates at their sampled stack. The feasible design failed its rating: rated peak 1.10 kW/kg against EM peak 1.58 kW/kg, nominal peak 1.56 kW/kg, rated continuous 0.26 kW/kg (5.5 kW against 12 kW required).

Probe (verified, run read-only on the cached map, 2026-11-30, LattePanda, 8 workers): design `f0ba4ede038c` (8/6, OD 168 mm, sampled stack 101.5 mm), map restacked and the full scan run at three stacks. Required torque 43.2 N·m, margin 1.05.

| Stack mm | Total length mm | Mass kg | Worst ratio (torque = power) | EM-feasible windings | Scan s |
|---|---|---|---|---|---|
| 101.5 | 134 | 11.3 | 0.784 | 0 | 403 |
| 132.0 | 165 | 14.5 | 0.994 | 0 | 434 |
| 162.5 | 195 | 17.6 | 1.151 | 15 | 446 |

The worst ratio grows as about stack^0.82 (sub-linear: the 170 A device peak, cut to 116 to 126 A by the ripple limit, and the 300 V bus bind). It grows smoothly over these three points. This lamination reaches 1.05 at about 145 mm, inside the 180 mm limit, so the sampled 101.5 mm hid a feasible lamination.

## Decisions (builder, 2026-11-30)

1. **Option A, stack solve per candidate.** Option B (stack prior scaled to OD) still compares by the draw. Option C (more samples) costs 10 to 18 min per design and only improves luck. Option D (fixed volume, no floor) drops the owner's power floor. The probe shows the worst ratio is smooth and rising in the stack, and the map is reused exactly, so A costs scans only (no new map).
2. **The generator no longer samples the stack in this mode.** The stack is the top of the range: min(1.2 x OD, `max_length_m` minus both end windings). LHS dimension `u[1]` is left unused, so the other seven dimensions stay as in the normal mode for the same seed. A lamination whose end windings alone reach `max_length_m` is dropped under "length".
3. **Stack target** (`SearchSettings.stack_target`): max(`resolved_margin`, 1 + `TORQUE_FLOOR`) x (1 + `rated_allowance`). The rated set asks 1 + `TORQUE_FLOOR` (1.10, `cooling.py:44`) times the required torque, and both factors cover EM model error, so the larger one is taken, not the product. `rated_allowance` default `RATED_ALLOWANCE` = 0.12: the loss torque cuts the rated shaft torque 10.1 to 11.8 % on the 8/6 screening case (`docs/bike-v1-gates-results.md`, rounded up). The smoke finalist's 1.44 (EM peak over rated peak) is one point from a rating that failed at the base speed, so it is recorded, not used. Default target with 10JNEX900: 1.10 x 1.12 = 1.232.
4. **Bracket.** Top `hi` = the candidate's stack. Bottom `lo` = hi x target x T_req / `Stage1.torque_upper` (the optimistic bound is linear in the stack, so no shorter stack can meet the target), clipped to hi.
5. **Root search** (`solve_stack`): scan `hi`. If it misses the target, keep `hi`: the evaluation runs there at the normal margin and the note says the target was not reached. Else log-secant on worst ratio = c x stack^e, with e = `STACK_EXPONENT0` 0.8 for the first step (the probe's 0.82 rounded down, so the first guess lands just short), then e from the last two scans clamped to [0.2, 2.0]. Each guess is clipped into [a + 0.1 (b - a), b - 0.1 (b - a)] once a bracket (a missing, b meeting) exists, else into [lo, b). Stop when b - a <= `STACK_TOL_REL` (0.02) x b, at b == lo, or after `MAX_STACK_SCANS` (6) scans. Return b, the shortest scanned stack that meets the target. Expected 3 to 4 scans.
6. **"Meets the target"** means at least one winding in the scan has worst ratio >= target (`max(p.worst for p in choice.scan)`). The evaluation then chooses its winding at the solved stack with the normal margin, from the scan the solve already ran (no extra scan).
7. **Mass and length** come from the solved machine: `stage` is replaced by `dataclasses.replace(stage, mass=active_mass(solved))`. The `Evaluation.design` carries the solved stack. `Evaluation.id` stays the candidate id (hash of the design at `hi`), so resume works unchanged.
8. **Hard limits before stage 2** run on the machine at `lo` (bending is best at the shortest stack, the other limits do not depend on the stack). The evaluation checks them again at the solved stack, so a bending failure there makes the design infeasible: a longer stack cannot pass.
9. **Shortlist order** in this mode uses the estimated mass at `stack_estimate` = clip(hi x target x T_req / (`BOUND_SHARE` x torque_upper), lo, hi), not the mass at `hi`.
10. **Finalist that fails the rated check:** no change. The next finalist in rank is rated, and the winner is the lightest rated feasible finalist. A longer-stack retry costs about 3 h per attempt and the continuous rating may bind, which the stack solve does not target (smoke finalist: 5.5 kW rated continuous against 12 kW). `rated_allowance` is the lever. The smoke re-run records rated peak over EM peak for every rated finalist, to set it.
11. **Where the switch lives:** `SearchSettings.stack_solve` and `rated_allowance`; `BikeSpec.settings` accepts both keys; both example specs set `"stack_solve": true`. They are in `repr(settings)`, so in the run hash.

Inferred, not verified: that the worst ratio is monotone in the stack for all laminations (discrete windings can make steps; the solve never returns a stack that missed the target, but may return one up to 2 % long or longer when the scan cap stops it), and the scan count per design. Open owner input: the bike target numbers (30 kW peak, 12 kW continuous, 200 mm OD, 180 mm length) stay the Tracker row they are on; this plan does not change them.

Cost: 3 to 4 scans at about 7 min each add about 25 min per design in density mode (wire mode: seconds). The smoke run (6 designs, 2 finalists) goes from 4.4 h to about 10 h: about 6 x 40 min of designs and up to 2 x 3 h of ratings.

Accuracy against the 10 to 15 % target: the stack solve does not change any model. It moves each design to the stack where the EM envelope gives 1.232 x the required torque and power, so the EM peak kW/kg of the designs compare at the same power. The ranking error is the model error (about 10 to 12 % between EM peak and the rated shaft peak) plus 2 % from the stack tolerance.

## Review Focus

- A lamination that meets the margin but not the target at the length limit: it stays at `hi`, EM-feasible, with the note "stack target ... not reached" (Task 2).
- Cancel during the stack search: status `cancelled`, so no design line is written and the resume evaluates it again (Task 2).
- A worst ratio with a step (discrete windings): the solve returns a stack whose own scan met the target, within `MAX_STACK_SCANS` (Task 1).
- A candidate whose bending fails at `hi` but passes at `lo`: it is not rejected before stage 2 (Task 3).
- The default search: one winding scan per design, stack unchanged, `stack_target` None passed (Tasks 2 and 3).

---

### Task 1: Stack solver

**Files:**
- Create: `src/srmapp/stack.py`
- Test: `tests/app/test_app_stack_solve.py` (new; `test_app_stack.py` already exists for `restack`)

**Interfaces:**
- Produces:
  - Constants: `RATED_ALLOWANCE = 0.12`, `STACK_TOL_REL = 0.02`, `MAX_STACK_SCANS = 6`, `STACK_EXPONENT0 = 0.8`, each with a one-line source comment (Decisions 3 and 5).
  - `at_stack(machine: RadialSRMParams, stack_m: float) -> RadialSRMParams` (model_copy with `stack_length`).
  - `lower_stack(machine: RadialSRMParams, stage: Stage1, req: Requirements, target: float) -> float` (Decision 4).
  - `stack_estimate(machine, stage, req, target) -> float` (Decision 9).
  - `@dataclass(frozen=True) class StackSolve: stack_m: float; worst: float; reached: bool; target: float; scans: tuple[tuple[float, float], ...]` (stack, worst, in scan order) with property `note -> str`: reached gives `f"stack solved: {stack_m*1e3:.1f} mm for worst ratio {target:.3f} ({len(scans)} scans)"`, else `f"stack target {target:.3f} not reached at the length limit: worst ratio {worst:.3f} at {stack_m*1e3:.1f} mm"`.
  - `solve_stack(worst: Callable[[float], float], lo: float, hi: float, target: float, *, rel_tol: float = STACK_TOL_REL, max_scans: int = MAX_STACK_SCANS) -> StackSolve` (algorithm: Decision 5; `worst` is called once per scan, never twice at one stack).

- [ ] **Step 1: Write the failing tests**

```python
def law(s):       # the probe's shape: 1.151 at 162.5 mm, exponent 0.82
    return 1.151 * (s / 0.1625) ** 0.82

ROOT = 0.1625 * (1.232 / 1.151) ** (1 / 0.82)

def test_power_law_converges_in_few_scans():
    r = solve_stack(law, 0.05, 0.2, 1.232)
    assert r.reached and ROOT <= r.stack_m <= ROOT / (1 - STACK_TOL_REL)
    assert law(r.stack_m) >= 1.232 and len(r.scans) <= 4 and r.scans[0][0] == 0.2

def test_target_missed_at_the_top_keeps_the_top():
    r = solve_stack(lambda s: 1.07, 0.05, 0.2, 1.232)
    assert (r.reached, r.stack_m, len(r.scans)) == (False, 0.2, 1) and "not reached" in r.note

def test_feasible_at_the_bottom_returns_the_bottom():
    r = solve_stack(lambda s: 5.0, 0.05, 0.2, 1.232)
    assert r.reached and r.stack_m == 0.05 and len(r.scans) == 2

def test_bottom_at_top_scans_once():
    r = solve_stack(law, 0.2, 0.2, 1.232)
    assert r.reached and r.stack_m == 0.2 and len(r.scans) == 1

def test_step_never_returns_a_missing_stack():
    step = lambda s: 2.0 if s >= 0.15 else 0.5
    r = solve_stack(step, 0.05, 0.2, 1.232)
    assert r.reached and 0.15 <= r.stack_m <= 0.2 and len(r.scans) <= MAX_STACK_SCANS
    assert all(w >= 1.232 for s, w in r.scans if s == r.stack_m)

def test_each_stack_scanned_once():
    seen = []
    solve_stack(lambda s: seen.append(s) or law(s), 0.05, 0.2, 1.232)
    assert len(seen) == len(set(seen))

def test_bounds_and_estimate():
    # machine make_8_6(), stage = stage1(req, machine) with req from test_app_evaluate._req()
    lo = lower_stack(m, stage, req, 1.232)
    assert lo == pytest.approx(min(m.stack_length, m.stack_length * 1.232 * req.peak_torque_nm / stage.torque_upper))
    est = stack_estimate(m, stage, req, 1.232)
    assert lo <= est <= m.stack_length
    assert est == pytest.approx(min(m.stack_length, max(lo, lo / BOUND_SHARE)))
    assert at_stack(m, 0.05).model_dump(exclude={"stack_length"}) == m.model_dump(exclude={"stack_length"})
```

- [ ] **Step 2: Run them to verify they fail**

Run: `PYTHONPATH=src .venv/bin/python -m pytest tests/app/test_app_stack_solve.py -q`
Expected: FAIL, `ModuleNotFoundError: srmapp.stack`.

- [ ] **Step 3: Implement `src/srmapp/stack.py`** with the interfaces above. Imports: `Stage1`, `BOUND_SHARE` from `.sizing.stage1`, `Requirements`. No srmcore solver imports.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `PYTHONPATH=src .venv/bin/python -m pytest tests/app/test_app_stack_solve.py tests/app/test_app_layering.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/srmapp/stack.py tests/app/test_app_stack_solve.py
git commit -m "feat(srmapp): stack-length solver on the winding-scan worst ratio"
```

### Task 2: Stack solve in `evaluate_stage2`

**Files:**
- Modify: `src/srmapp/evaluate.py` (`evaluate_stage2`, lines 132-336)
- Test: `tests/app/test_app_stack_solve.py`

**Interfaces:**
- Consumes: Task 1 (`solve_stack`, `lower_stack`, `at_stack`, `StackSolve.note`).
- Produces: `evaluate_stage2(..., stack_target: float | None = None)`. None keeps today's path exactly. With a value: after the map (`raw`, at `machine.stack_length` = hi) and `on_scan`, `worst(s)` builds `m_s = at_stack(machine, s)`, `r_s = with_end_winding(restack(raw, machine, m_s), end_winding_inductance(m_s, image_factor=END_IMAGE_FACTOR))`, runs `choose_turns(r_s, m_s, req, ...)` with the same keyword arguments as the normal call, keeps `(m_s, r_s, choice)` per stack and returns `max((p.worst for p in choice.scan), default=0.0)`. Then `machine, result, choice` are those of the solved stack, `design` is updated with `machine`, `stage = dataclasses.replace(stage, mass=active_mass(machine))`, `l_end` is that of `machine`, and `StackSolve.note` is the first note. `ScanCancelled` and other errors inside the solve are handled as for the normal scan (status `cancelled`, or the failed evaluation with the exception name).

- [ ] **Step 1: Write the failing tests.** Helper `_run_stack(monkeypatch, slope, **kw)`: as `test_app_loss_only._run`, mock `srmapp.evaluate.build_map` (returns `_map(stage)`) and `srmapp.evaluate.choose_turns` with a wrapper that calls the real `choose_turns` (`max_turns=30`) and replaces every scan point's ratios with `w = slope * machine.stack_length / HI` (HI = `make_8_6().stack_length`), sets `feasible = w >= margin`, `ranked` = the feasible points, and records `(machine.stack_length, result)` per call. Run with `thermal=False`.

```python
def test_stack_solve_moves_the_design_to_the_solved_stack(monkeypatch):
    e, calls, stage = _run_stack(monkeypatch, 2.0, stack_target=1.232)
    s_star = HI * 1.232 / 2.0
    assert lower_stack(make_8_6(), stage, _req(), 1.232) < s_star          # precondition of the fixture
    assert s_star <= e.design.machine.stack_length <= s_star / (1 - STACK_TOL_REL)
    assert e.mass_kg == pytest.approx(active_mass(e.design.machine).iron + e.winding.copper_mass)
    assert e.error.startswith("stack solved:") and e.feasible

def test_stack_solve_reuses_the_last_scan(monkeypatch):
    e, calls, _ = _run_stack(monkeypatch, 2.0, stack_target=1.232)
    assert len(calls) == len({s for s, _ in calls}) and calls[0][0] == HI
    assert e.design.machine.stack_length in {s for s, _ in calls}

def test_stack_solve_restacks_the_map(monkeypatch):
    e, calls, stage = _run_stack(monkeypatch, 2.0, stack_target=1.232)
    s, r = calls[-1]
    np.testing.assert_allclose(r.torque_arkkio, _map(stage).torque_arkkio * s / HI, rtol=1e-12)

def test_target_missed_stays_at_the_top(monkeypatch):
    e, calls, _ = _run_stack(monkeypatch, 1.07, stack_target=1.232)
    assert len(calls) == 1 and e.design.machine.stack_length == HI
    assert e.feasible and "not reached" in e.error

def test_cancel_inside_the_stack_solve(monkeypatch):
    e, _, _ = _run_stack(monkeypatch, 2.0, stack_target=1.232, cancel_on_call=2)   # wrapper raises ScanCancelled
    assert e.status == "cancelled"

def test_no_stack_target_is_unchanged(monkeypatch):
    e, calls, _ = _run_stack(monkeypatch, 2.0)
    assert [s for s, _ in calls] == [HI] and e.design.machine.stack_length == HI
    assert not e.error.startswith("stack")
```

- [ ] **Step 2: Run them to verify they fail**

Run: `PYTHONPATH=src .venv/bin/python -m pytest tests/app/test_app_stack_solve.py -q`
Expected: the six new tests FAIL with `TypeError: unexpected keyword argument 'stack_target'`.

- [ ] **Step 3: Implement** the interface above in `evaluate_stage2`. Add `stack_target` to the docstring in one sentence.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `PYTHONPATH=src .venv/bin/python -m pytest tests/app/test_app_stack_solve.py tests/app/test_app_loss_only.py tests/app/test_app_rated_choice.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/srmapp/evaluate.py tests/app/test_app_stack_solve.py
git commit -m "feat(srmapp): evaluate_stage2 solves the stack length on the restacked map"
```

### Task 3: Generator, settings and search wiring

**Files:**
- Modify: `src/srmapp/sizing/generator.py` (`_machine`, `sample_candidates`), `src/srmapp/pipeline.py` (`SearchSettings`, `run_search`)
- Test: `tests/app/test_app_generator.py`, `tests/app/test_app_pipeline.py`

**Interfaces:**
- Consumes: Task 1 (`at_stack`, `lower_stack`, `stack_estimate`, `RATED_ALLOWANCE`), Task 2 (`evaluate_stage2(stack_target=)`).
- Produces:
  - `sample_candidates(..., stack_solve: bool = False)`: with True the stack is `min(1.2 * d_o, req.max_length_m - (active_length(m) - m.stack_length))` (only the first term without `max_length_m`); a non-positive stack counts under `"length"` (Decision 2).
  - `SearchSettings.stack_solve: bool = False`, `SearchSettings.rated_allowance: float = RATED_ALLOWANCE`; `__post_init__` raises ValueError for `rated_allowance < 0`; property `stack_target -> float | None` (Decision 3; None when `stack_solve` is False).
  - `run_search`: passes `stack_solve` to `sample_candidates` and `stack_target=settings.stack_target` to `evaluate_stage2`; in stack mode the hard-limit check runs on `at_stack(m, lower_stack(...))` and the shortlist sort's mass is `active_mass(at_stack(m, stack_estimate(...))).total` (Decisions 8 and 9). Without `stack_solve` every line of `run_search` acts as today.

- [ ] **Step 1: Write the failing tests**

```python
# test_app_generator.py; REQ = Requirements with max_outer_diameter_m 0.2, max_length_m 0.18, bike-like powers
def test_stack_solve_puts_every_stack_at_the_top():
    cands, dropped = sample_candidates(REQ, 12, seed=0, stack_solve=True)
    assert cands and dropped["length"] == 0
    for c in cands:
        m = c.design.machine
        assert active_length(m) == pytest.approx(0.18, abs=1e-9) or m.stack_length == pytest.approx(1.2 * m.stator_outer_diameter)

def test_stack_solve_without_length_limit_uses_1_2_od():
    cands, _ = sample_candidates(REQ.model_copy(update={"max_length_m": None}), 6, seed=0, stack_solve=True)
    assert all(c.design.machine.stack_length == pytest.approx(1.2 * c.design.machine.stator_outer_diameter) for c in cands)

# test_app_pipeline.py
def test_stack_target():
    assert SearchSettings().stack_target is None
    s = SearchSettings(stack_solve=True)
    assert s.stack_target == pytest.approx(max(s.resolved_margin, 1 + TORQUE_FLOOR) * (1 + RATED_ALLOWANCE))
    with pytest.raises(ValueError):
        SearchSettings(rated_allowance=-0.1)

def test_run_search_passes_the_stack_target(monkeypatch):      # evaluate_stage2 replaced by a recorder returning a failed Evaluation
    seen = _record(monkeypatch, SearchSettings(stack_solve=True, n_candidates=20, shortlist=3, thermal=False))
    assert seen and all(k["stack_target"] == pytest.approx(SearchSettings(stack_solve=True).stack_target) for k in seen)
    assert _record(monkeypatch, SearchSettings(n_candidates=20, shortlist=3, thermal=False))[0]["stack_target"] is None

def test_stack_mode_checks_limits_at_the_lower_stack(monkeypatch):
    # srmapp.pipeline.hard_limits replaced: bending "fail" when machine.stack_length > 0.6 * top stack
    res = _run_with_long_stack_bending_fail(monkeypatch, stack_solve=True)
    assert "bending" not in res.limit_rejected and res.evaluations
```

- [ ] **Step 2: Run them to verify they fail**

Run: `PYTHONPATH=src .venv/bin/python -m pytest tests/app/test_app_generator.py tests/app/test_app_pipeline.py -q`
Expected: the new tests FAIL (unexpected keyword `stack_solve`).

- [ ] **Step 3: Implement** the interfaces above. `pipeline.py` imports `TORQUE_FLOOR` from `.cooling` and the stack helpers from `.stack`.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `PYTHONPATH=src .venv/bin/python -m pytest tests/app/test_app_generator.py tests/app/test_app_pipeline.py tests/app/test_app_shortlist.py tests/app/test_app_stack_solve.py -q`
Expected: PASS, and the existing tests in these files pass unchanged.

- [ ] **Step 5: Commit**

```bash
git add src/srmapp/sizing/generator.py src/srmapp/pipeline.py tests/app/test_app_generator.py tests/app/test_app_pipeline.py
git commit -m "feat(srmapp): stack_solve search setting, generator at the top stack"
```

### Task 4: Bike spec, version, docs, PR

**Files:**
- Modify: `src/srmapp/bike_search.py` (`SETTING_KEYS`), `examples/bike_search_smoke.json`, `examples/bike_search.json`, `src/srmapp/__init__.py`, `docs/bike-search.md`, `docs/bike-v1-gates-results.md`, `CLAUDE.md`
- Test: `tests/app/test_app_bike_search.py`

**Interfaces:**
- Consumes: Task 3 (`SearchSettings.stack_solve`, `rated_allowance`).
- Produces: `SETTING_KEYS = ("n_candidates", "shortlist", "preset", "per_pole_set", "n_speeds", "stack_solve", "rated_allowance")`; both example specs carry `"stack_solve": true` in `settings`; srmapp `__version__ = "0.16.0"`.

- [ ] **Step 1: Write the failing tests**

```python
def test_spec_takes_stack_solve():
    spec = BikeSpec.model_validate_json(Path("examples/bike_search_smoke.json").read_text())
    s = settings_for(spec, 0)
    assert s.stack_solve and s.rated_allowance == RATED_ALLOWANCE
    off = spec.model_copy(update={"settings": {k: v for k, v in spec.settings.items() if k != "stack_solve"}})
    req = requirements_for(spec, 15, "jacket")
    assert run_hash(req, s) != run_hash(req, settings_for(off, 0))

def test_full_spec_takes_stack_solve():
    assert settings_for(BikeSpec.model_validate_json(Path("examples/bike_search.json").read_text()), 0).stack_solve
```

- [ ] **Step 2: Run them to verify they fail**

Run: `PYTHONPATH=src .venv/bin/python -m pytest tests/app/test_app_bike_search.py -q`
Expected: FAIL (`settings keys not allowed: ['stack_solve']` once the JSON has the key).

- [ ] **Step 3: Implement** the interfaces. Bump the version.

- [ ] **Step 4: Docs.**
  - `docs/bike-search.md`: section "Stack solve" (5 to 8 lines: what it does, target 1.232 and why, bracket and tolerance, cost about 25 min per density-mode design, the finalist rule unchanged); update "Time" with the new smoke estimate (about 10 h).
  - `docs/bike-v1-gates-results.md`: section "Stack solve" with Decisions 1 to 11 in short form, the probe table, and the line "Smoke re-run: Task 5".
  - `CLAUDE.md`: one sentence in the bike search paragraph: `SearchSettings.stack_solve` (bike specs only; srmapp 0.16.0) solves each candidate's stack to the shortest that meets the stack target on the restacked map, before the ranking; plan path.

- [ ] **Step 5: Run the tests and the CI sets**

Run: `PYTHONPATH=src .venv/bin/python -m pytest tests/app/test_app_bike_search.py tests/app/test_app_stack_solve.py tests/app/test_app_generator.py tests/app/test_app_pipeline.py tests/app/test_app_evaluate.py tests/app/test_app_loss_only.py -q` then `PYTHONPATH=src .venv/bin/python -m pytest -m "not slow" --ignore=tests/app -q`
Expected: PASS for both.

- [ ] **Step 6: Commit, push the branch `stack-solve`, open the PR, wait for CI green**

```bash
git add src/srmapp/bike_search.py src/srmapp/__init__.py examples/bike_search_smoke.json examples/bike_search.json docs/bike-search.md docs/bike-v1-gates-results.md CLAUDE.md tests/app/test_app_bike_search.py
git commit -m "feat(srmapp): stack solve in the bike specs, srmapp 0.16.0"
git push -u origin stack-solve
gh pr create --title "Bike search: stack-length solve per lamination" --body "<summary, test plan>"
```

### Task 5: Smoke run, record, step report, merge

**Files:**
- Modify: `docs/bike-v1-gates-results.md`, `docs/bike-search.md` (measured time)
- Create: `docs/reports/bike-v1-stack-solve.md` (from `docs/reports/TEMPLATE.md`), a row in `docs/reports/README.md`

- [ ] **Step 1: The controller runs the smoke search** on the branch head with the launch line of `docs/bike-search.md` (unit `bike-smoke`, `MemoryHigh=20G -p MemoryMax=24G -p MemorySwapMax=4G -p OOMPolicy=stop`), spec `examples/bike_search_smoke.json`, output `runs/bike-smoke-stack`, cache `cache-bike`. Expected time about 10 h. Then `report --spec examples/bike_search_smoke.json runs/bike-smoke-stack`.

- [ ] **Step 2: Record** in `docs/bike-v1-gates-results.md`, section "Stack solve", subsection "Smoke run record": candidates sampled, dropped (validator, fit, length), stage 1 rejected, limit rejected, designs evaluated, how many feasible (against 1 of 10 before), per design the solved stack, scans and seconds (from the `stack solved` note and `seconds`), how many missed the target at the length limit, EM peak kW/kg range, each finalist's rated continuous and peak kW/kg and verdict, rated peak over EM peak per finalist (the data for `rated_allowance`), winner or none, wall time, memory peak. Write the numbers as they came, including a run with no winner.

- [ ] **Step 3: Step report** `docs/reports/bike-v1-stack-solve.md` and the README row ("Bike v1, stack solve | Stack-length solve per lamination | date | #PR | link"). Commit to the branch, push, wait for CI green, merge.

- [ ] **Step 4: Project records** (controller, per `CLAUDE.md`): the Notion project-history page (section and dated row) and the progress Tracker (row status, Status note, Owner summary and progress lead in plain words with the accuracy line). The tracker row is Done only when the smoke record and the report are on main.
