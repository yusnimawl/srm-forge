# Rated thermal check as a statistical stack (root-sum-square): implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking. Implementers: Sonnet. Reviewers: Opus. Runs that take hours (Task 9) are started by the controller, not by an implementer and not inside a test.

**Goal:** The rated hot-spot check and the rated ratings stop putting every budget row at its unfavourable end at once. They use a statistical stack: per-row costs measured one row at a time at the operating point, linked rows summed first (liner + contact), then root-sum-square. The worst case (every row at once, today's rated set) is still computed and shown beside the rated numbers everywhere a rating is reported. Accuracy wording everywhere: "statistical stack (root-sum-square, linked rows summed)".

**Architecture:** (1) `srmapp.cooling` gets the stack rule as data and two pure functions (`LINKED_ROWS`, `TORQUE_ROWS`, `stack_k`, `stack_ask`). (2) `srmapp.thermal` gets the stack primitives on a `ThermalContext` (`need`, `reaches`, `stack_top`, `stack_steady`, `stack_peak`). (3) `check_requirement(rows=None)` is the stack check (the new default), `rows=frozenset(ROWS)` stays the worst-case check. (4) `rate_speed`'s bracket search is shared by a new `rate_speed_stack`; `Rating.rated` becomes the stack set, `Rating.worst` holds the all-rows set. (5) `Evaluation` gains the worst-case check and kW/kg; srmweb, the web Thermal tab, the run report, the case and candidate tables and the bike search report show both.

**Tech Stack:** Python 3.12, numpy, pytest; React 19 + TypeScript + vitest for `web/`. No new dependency. No srmcore change (the engine digest and `ENGINE_REVISION` stay).

**Spec:** this plan; owner decision 2026-12-04 (recorded in core spec §11 by Task 10); evidence `runs/rated-row-diagnosis-k17/checks.jsonl` and `summary.md` (srmapp 0.17.0); the rated set today: `src/srmapp/thermal.py` (`check_requirement`, `rate_speed`, `rate_context`), `src/srmapp/cooling.py` (`ROWS`, `coefficients`).

## Facts this plan rests on (checked while planning)

**F1. Costs are about additive, so worst case ≈ linear sum.** 6/4 finalist (`r15-jacket-1`, winding 30x1 @ 136.1 A): nominal headroom 46.0 K; single-row costs iron 18.4, liner 11.3, em_torque 10.4, contact 9.5, mechanical_loss 2.0, lamination_k 1.9, cross_wire 1.2, others about 0; sum 54.9 K against the all-rows cost 55.2 K (headroom −9.2 K). With liner + contact = 20.8 K: RSS = sqrt(18.4² + 20.8² + 10.4² + 2.0² + 1.9² + 1.2²) = 29.81 K, so the stack headroom is about +16.2 K.

**F2. The 8/6 finalist (`r15-jacket-2`) fails on reach, not heat.** Every one of its 12 checked windings passes every single row alone (except em_torque alone on the two windings at the end of the ranked list) but the all-rows set fails "no stroke reaches the required torque" at 6630 rpm. Its heat is iron-dominated (nominal headroom 60.6 K; iron alone 6.7 K, so an iron cost of about 54 K; liner 6.2, contact 7.5, mechanical_loss 5.2, lamination_k 2.9). The all-rows failure is the **combination** of the EM torque factor (1.10 or more) with the extra loss torque of the iron and mechanical rows, all of which raise the EM torque the stroke must give (`ThermalContext.covering_stroke`: `need = (T + (iron_w x iron_factor + mech) / omega) x torque_factor`). So how em_torque, iron and mechanical_loss combine **in torque** decides the 8/6.

**F3. Three rows change the stroke, the rest change only the network.** `coefficients` changes `torque_factor` (em_torque), `iron_factor`/`iron_factor_continuous` (iron) and `mechanical_loss(unfavourable=)` (mechanical_loss); these change the stroke ask and so the copper and iron heat. The other rows change only the thermal network, so they reuse the nominal stroke (stroke cache key `(rpm, ask)`). `thermal_mesh` changes no coefficient at all; `end_winding_model` changes only `end_capacity_factor` (transients only).

**F4. Timing of today's check per winding** (warm caches, `checks.jsonl`): nominal 144 to 161 s, iron 101 to 498 s (new strokes), em_torque 38 to 157 s, mechanical_loss 77 to 87 s, each network-only row 18 to 28 s; the sum of nominal and every single row per winding is 559 to 1065 s. The all-rows check alone is 20 to 141 s warm. The finalist evaluations of `runs/bike-smoke-stack` took 8415 s (6/4) and 9927 s (8/6), no rating made (both failed).

**F5. Consumers of `Rating.rated`:** `srmapp.thermal_summary` (verdict, speeds, iron band), `srmapp.evaluate._rated_kw_per_kg`, `srmweb.serialize.rating_json` (zip nominal/rated), `srmapp.limits.gap_limit` (`rating.rated[-1]` rotor and bore temperatures), `rate_context`'s own gap and stress (`rated[-1]`), tests `test_thermal_rate.py`, `test_thermal_check.py`. Nothing rebuilds a `Rating` or `Evaluation` from JSON (the web store keeps JSON for display only).

## The rule (S1 to S7)

**S1. Row cost.** At an operating point (speed, shaft torque T) a row's cost is `c_r = max(0, H_r - H_0)` in K, where H is the steady hot spot (continuous) or the maximum hot spot of the peak transient (peak), H_0 from the nominal set (no row) and H_r from the set with only row r at its unfavourable end. Each set uses its own covering stroke (so the em_torque, iron and mechanical_loss costs include the heat of their larger current and loss). For the peak each set starts from its own steady state at the start torque. Rows that cannot move the result are 0 without a solve: `thermal_mesh` always, `end_winding_model` in steady state (F3).

**S2. Linked rows.** `LINKED_ROWS = (("liner", "contact"),)`: their costs are summed before the RSS (both are the coil-to-iron heat path). Every other row is its own group.

**S3. Stack.** `S = sqrt(sum over groups of g²)`; the stack hot spot is `H_0 + S`, at H_0's location. Pass when `H_0 + S <= limit` at the required continuous torque (steady) and at the required peak torque (transient) at every rating speed.

**S4. Reach (em_torque and "no stroke").** em_torque is a torque factor, not a heat source. It enters the heat stack (S3) only through the heat of its own larger stroke, like any other row. Whether a stroke exists at all is a separate pass/fail test in torque units, with the same statistical combination: `n_0` and `n_r` are the EM torques (N·m) the covering strokes of the nominal set and of each row in `TORQUE_ROWS = ("em_torque", "iron", "mechanical_loss")` must give at shaft torque T; the stack ask is `n_0 + sqrt(sum_r max(0, n_r - n_0)²)`. The point reaches when every `n_r` exists and a stroke exists at the stack ask (`min_copper_stroke`, drive model only). The stack ask is at least the largest single ask, so a row that cannot be reached alone also fails the stack. Failure gives `NO_STROKE`. **Owner decision O1 below.**

**S5. Runaway.** A thermal runaway or no steady state in any set fails the point (`HOT_SPOT_ABOVE`, cost `BIG_K` in a rating bracket), as today.

**S6. Ratings.** Continuous and peak torque per speed come from the bracket search of `rate_speed` with `f(T) = H_0(T) + S(T) - limit` (`BIG_K` where S4 fails). The bracket top is the stack shaft top: `T_0 - sqrt(sum_r max(0, T_0 - T_r)²)` over `TORQUE_ROWS`, with `T_0`, `T_r` from `ThermalContext.shaft_top` for the nominal set and each single row (all from the one stroke at the EM top, so no new stroke); the bracket stays on the feasible side when the exact reach is a little lower. The budget shares (tornado) are the stack's own row costs at the rated continuous torque (no separate solve loop any more).

**S7. Worst case beside.** The all-rows set is unchanged and is computed beside: the all-rows check for the chosen winding (`Evaluation.worst_check`) and the all-rows rating (`Rating.worst`, `worst_*_kw_per_kg`). Rotor stress, gap closure (`Rating.gap`, `limits.gap_limit`) and the temperature fields keep using the all-rows set: they are limits and pictures, not the hot-spot margin, and the all-rows temperatures are the safe side. The notes say so.

## Owner decisions this plan flags

- **O1. Reach under the stack (S4).** Default (this plan): the EM reach uses the same statistical stack in torque units (em_torque, iron and mechanical_loss are independent sources: torque model error, iron-loss scatter, bearing and windage band). Alternative: keep the reach worst case (every torque row at once, today's behaviour); then the 8/6 finalist stays infeasible on reach whatever the heat stack gives (F2). The owner's 2026-12-04 decision names the hot-spot margin only, so this is a real choice and it decides the 8/6. The worst-case reach result is shown beside either way (the worst-case check), so the owner sees both after Task 9. Switching to the alternative later is a change inside `stack_reaches` only.
- No other owner decision: S1 to S3 are the owner's rule; S5 and S7 keep today's safe behaviour.

## Global Constraints

- srmapp 0.17.0 becomes 0.18.0 (`src/srmapp/__init__.py`; check `grep -rn "0\.17\.0" src tests`). srmweb 0.12.4 becomes 0.12.5 (`src/srmweb/__init__.py`), `web/package.json` 0.12.0 becomes 0.12.1. srmcore stays 0.8.0. The bike search run hash includes the srmapp version, so older output folders are refused on resume; intended.
- Work in a worktree on branch `rss-rated-stack`; run with `PYTHONPATH=src` (`PYTHONPATH=src:tests` for examples), because the shared `.venv` imports the main checkout otherwise. Ad-hoc scripts that build maps need `if __name__ == "__main__":`. Caches for long runs under the repo's ignored `cache/` or `cache-bike/`, never /tmp.
- Fast tests only: literals and fake contexts, no map builds. Before the PR: `PYTHONPATH=src python -m pytest tests/app -m "not slow" -q`, `PYTHONPATH=src python -m pytest -m "not slow" --ignore=tests/app -q` (holds the `EvaluationOut` parity test), `cd web && npx vitest run && npm run build`.
- `rate_speed`'s numbers do not change: `tests/app/test_thermal_rating_core.py` passes **unmodified**.
- Correctness before speed: every row cost is a real solve at the point (no cost reused from another torque). Do not cache `ThermalSolver` objects across speeds (each holds a factorisation; about 10 per speed would hold too much memory); make them per stack evaluation.
- Code by PR with CI green. Markdown-only follow-ups may go straight to main. Comments describe the code as it is. Writing style: `docs/writing-plan.md`. Owner-facing text: plain names, at most 5 lines per section, accuracy against the 10 to 15 % target.

## Review Focus

1. Costs are one-sided (`max(0, ·)`); liner and contact are summed **before** squaring; `thermal_mesh` and steady `end_winding_model` are 0 without a solve, and a test pins why (F3).
2. S4: the stack ask is never below the largest single ask; a missing single covering stroke fails the stack; `reaches` uses the drive model only (no FE stroke).
3. em_torque is counted once in the heat stack (through its own stroke) and once in the reach; no other row's stroke gets the torque factor.
4. Peak: each set starts from its **own** steady state at the start torque (`end_winding_model` from the nominal state, F3); the stack peak uses the maximum over each trace, as `peak_transient` does.
5. `Rating.rated` is the stack set and feeds every kW/kg and verdict; `Rating.worst` feeds stress, gap closure, `limits.gap_limit` and the temperature fields.
6. Every new `Evaluation` field is in `EvaluationOut` (parity test), and older stored evaluations without them still load (fields default to None).
7. `test_thermal_rating_core.py` unchanged and green.

---

### Task 1: Stack rule as data (`srmapp.cooling`)

**Files:**
- Modify: `src/srmapp/cooling.py`
- Test: `tests/app/test_thermal_stack.py` (new)

**Interfaces:**
```python
LINKED_ROWS: tuple[tuple[str, ...], ...] = (("liner", "contact"),)   # summed before the RSS: one heat path
TORQUE_ROWS = ("em_torque", "iron", "mechanical_loss")                # rows that change the stroke's EM ask
STEADY_ZERO = frozenset({"thermal_mesh", "end_winding_model"})        # cannot move a steady hot spot
PEAK_ZERO = frozenset({"thermal_mesh"})                               # cannot move a transient hot spot
STACK_RULE = "statistical stack (root-sum-square, linked rows summed)"

def stack_k(costs: Mapping[str, float]) -> float:
    """Root-sum-square of the row costs (K), each LINKED_ROWS group summed first. Missing rows count 0."""

def stack_ask(nominal: float, asks: Mapping[str, float]) -> float:
    """nominal + root-sum-square of max(0, ask - nominal) over `asks` (EM torques, N·m)."""
```

- [ ] **Step 1: Write the failing tests** in `tests/app/test_thermal_stack.py`

```python
import math

import pytest

from srmapp.cooling import (LINKED_ROWS, PEAK_ZERO, ROWS, STEADY_ZERO, TORQUE_ROWS, coefficients, stack_ask, stack_k,
                            CoolingSetup)
from conftest import make_8_6

DIAG = {"iron": 18.4, "liner": 11.3, "em_torque": 10.4, "contact": 9.5, "mechanical_loss": 2.0,
        "lamination_k": 1.9, "cross_wire": 1.2, "air_gap": 0.0, "cooling_h": 0.0}   # runs/rated-row-diagnosis-k17


def test_stack_of_the_6_4_finalist():
    s = stack_k(DIAG)
    assert s == pytest.approx(math.sqrt(18.4**2 + 20.8**2 + 10.4**2 + 2.0**2 + 1.9**2 + 1.2**2))
    assert s == pytest.approx(29.81, abs=0.01)
    assert 46.0 - s == pytest.approx(16.2, abs=0.05)


def test_linked_rows_add_before_the_square():
    assert stack_k({"liner": 3.0, "contact": 4.0}) == pytest.approx(7.0)
    assert stack_k({"liner": 3.0, "iron": 4.0}) == pytest.approx(5.0)
    assert stack_k({}) == 0.0
    assert all(set(g) <= set(ROWS) for g in LINKED_ROWS) and set(TORQUE_ROWS) <= set(ROWS)


def test_stack_ask_is_at_least_every_single_ask():
    a = stack_ask(10.0, {"em_torque": 11.0, "iron": 10.4, "mechanical_loss": 9.9})
    assert a == pytest.approx(10.0 + math.sqrt(1.0 + 0.16))
    assert a >= 11.0


def test_zero_rows_change_no_coefficient_they_could_not():
    m = make_8_6()
    base = coefficients(CoolingSetup(), m, 3000.0, frozenset(), None)
    mesh = coefficients(CoolingSetup(), m, 3000.0, frozenset({"thermal_mesh"}), None)
    ends = coefficients(CoolingSetup(), m, 3000.0, frozenset({"end_winding_model"}), None)
    strip = lambda c, **kw: {**vars(c), "notes": (), **kw}                     # noqa: E731
    assert strip(mesh) == strip(base)
    assert strip(ends, end_capacity_factor=1.0) == strip(base) and ends.end_capacity_factor > 1.0
    assert "thermal_mesh" in STEADY_ZERO & PEAK_ZERO and "end_winding_model" in STEADY_ZERO - PEAK_ZERO
```
(`Coefficients` is a frozen dataclass; if `vars` does not work on it use `dataclasses.asdict`. Fluid fields compare by value.)

- [ ] **Step 2: Run, expect failure** — `PYTHONPATH=src python -m pytest tests/app/test_thermal_stack.py -q` → ImportError.
- [ ] **Step 3: Implement** the constants and the two functions after `ROWS` in `cooling.py`:

```python
def stack_k(costs):
    linked = {r for g in LINKED_ROWS for r in g}
    groups = [sum(costs.get(r, 0.0) for r in g) for g in LINKED_ROWS]
    groups += [v for r, v in costs.items() if r not in linked]
    return math.sqrt(sum(g * g for g in groups))


def stack_ask(nominal, asks):
    return nominal + math.sqrt(sum(max(0.0, a - nominal) ** 2 for a in asks.values()))
```
- [ ] **Step 4: Run** — same command, PASS.
- [ ] **Step 5: Commit** — `git commit -am "feat(srmapp): statistical stack rule for the rated budget rows"`

---

### Task 2: Stack primitives on the thermal context

**Files:**
- Modify: `src/srmapp/thermal.py`
- Test: `tests/app/test_thermal_stack.py`

**Interfaces:**
```python
class ThermalContext:
    def need(self, rpm: float, rows: frozenset, torque: float) -> float | None:
        """EM torque (N·m) the covering stroke of the shaft `torque` must give for the set `rows`
        ((torque + loss torque) x torque factor, the `need` of `covering_stroke`); 0 for torque <= 0; None when no
        stroke covers it."""
    def reaches(self, rpm: float, em_nm: float) -> bool:
        """A stroke of at least `em_nm` exists (drive model only, `min_copper_stroke`; no FE). Cached."""
    def stack_top(self, rpm: float, em_top: float) -> tuple[float, bool]:
        """Stack shaft top (S6) and whether any set fell back (no stroke at em_top)."""

@dataclass(frozen=True)
class StackPoint:
    hot: HotSpot                         # nominal hot spot + stack_k, at the nominal location
    stack_k: float
    costs: dict[str, float]              # every row of ROWS, K
    nominal: Temperatures                # the nominal set's state (rotor and bore temperatures come from it)
    states: dict[str, Temperatures]      # per solved row, for the peak's start
    steps: int = 0                       # peak only: the nominal transient's step count

def stack_reaches(ctx, rpm: float, torque: float) -> bool        # S4
def stack_steady(ctx, rpm: float, torque: float) -> StackPoint | None
    """None when S4 fails; raises ThermalRunaway when any set runs away. torque 0 is the zero-load state."""
def stack_peak(ctx, rpm: float, torque: float, start: StackPoint, duration_s: float) -> StackPoint | None
    """Each set's `peak_transient` from its own start (`start.states.get(row, start.nominal)`); `hot` from the
    maxima; None when S4 fails; raises ThermalRunaway."""
```

Implementation notes:
- `need`: refactor the `need` expression in `covering_stroke` into one helper `_need(rpm, rows, torque, s)` used by both, so the two cannot drift.
- `reaches`: `min_copper_stroke(self.capped, self.ref.machine, self.req.bus_voltage_v, self.hot.resistance, rpm, em_nm * (1 - _TORQUE_TOL)) is not None`, cached in a dict keyed `(rpm, em_nm)`.
- `stack_reaches(ctx, rpm, T)`: `T <= 0` → True; `n0 = ctx.need(rpm, frozenset(), T)`, `n_r` for each `TORQUE_ROWS` row; any None → False; else `ctx.reaches(rpm, stack_ask(n0, n))`.
- `stack_steady`: sets = nominal plus every row not in `STEADY_ZERO`; for each `ThermalSolver(ctx.at(rpm, rows)[1].problem)` (via `ctx.solver_for`), `load = ctx.load_at(rpm, rows)(T)`, `solver.steady(load)`; costs one-sided, zero rows 0.0; `hot = HotSpot(h0 + stack_k(costs), loc0)`.
- `stack_peak`: sets = nominal plus every row not in `PEAK_ZERO`; `peak_transient(solver, start_state, load, duration_s)`; cost from each `top.temperature_c`.

- [ ] **Step 1: Write the failing tests** (append). Build a fake context on the real small solver of `tests/app/test_thermal_rating_core.py` (copy `make_solver` with a `g` argument; do not import across test files): each set's hot-lump conductance is `G / prod(F[r] for r in rows)`, loss `A_LOSS x T²`, `T_COOL` 40 °C, so the steady hot spot is `40 + A T² prod(F)/G` and the analytic cost of row r is `A T² (F[r] - 1)/G`.

```python
class FakeCtx:
    """need = T x (1.1 with em_torque) + 0.2 with iron; reach up to `top` N·m of EM torque."""
    def __init__(self, factors, top=50.0, limit=140.0):
        self.f, self.top, self.limit, self.req = factors, top, limit, None
    def _g(self, rows):
        return G / math.prod(self.f.get(r, 1.0) for r in rows)
    def solver_for(self, rpm, rows):
        return lambda: make_solver(g=self._g(rows))
    def load_at(self, rpm, rows):
        return lambda T: None if self.need(rpm, rows, T) is None else loss_fn(A_LOSS * T * T)
    def need(self, rpm, rows, T):
        n = T * (1.1 if "em_torque" in rows else 1.0) + (0.2 if "iron" in rows else 0.0)
        return n if n <= self.top else None
    def reaches(self, rpm, em):
        return em <= self.top
```
Tests:
1. `stack_steady(FakeCtx({"iron": 1.3, "liner": 1.2, "contact": 1.1}), 1000.0, 2.0)`: `costs["iron"] ≈ A·4·0.3/G`, liner and contact summed in `stack_k`, `hot.temperature_c ≈ 40 + A·4/G + stack_k(costs)` (rel 1e-6), `costs["thermal_mesh"] == costs["end_winding_model"] == 0.0`.
2. S4: with `top` between the largest single ask and the stack ask, `stack_steady` returns None while each `need` exists; with `top` below a single ask also None.
3. `stack_peak` from `stack_steady(…, 1.0)` at 3.0 N·m: hot = nominal max + RSS of per-set maxima differences (compute expected with direct `peak_transient` calls in the test).
4. Runaway: a factor that makes one set run away (`ThermalRunaway` from the solver, e.g. a load fn that raises it for that set) propagates from `stack_steady`.

- [ ] **Step 2: Run, expect failure** — ImportError on `stack_steady`.
- [ ] **Step 3: Implement** as in the notes.
- [ ] **Step 4: Run** — `PYTHONPATH=src python -m pytest tests/app/test_thermal_stack.py tests/app/test_thermal_drag.py tests/app/test_thermal_rating_core.py -q` → PASS (the `_need` refactor keeps the drag tests green).
- [ ] **Step 5: Commit** — `git commit -am "feat(srmapp): stack hot spot and reach at an operating point"`

---

### Task 3: The stack check (`check_requirement`)

**Files:**
- Modify: `src/srmapp/thermal.py`
- Test: `tests/app/test_thermal_check.py`, `tests/app/test_thermal_stack.py`

**Interfaces:**
```python
@dataclass(frozen=True)
class RequirementCheck:
    ...                                   # existing fields unchanged
    headroom_k: float = float("nan")      # smallest limit - hot spot over the checked torques, the failing one
                                          # included; nan when no hot spot was found (no stroke at the first point)

def check_requirement(ctx, n_speeds: int = 6, rows: frozenset | None = None) -> RequirementCheck:
    """rows None: the statistical stack (S1 to S5), the rated check. A frozenset: that one set at its unfavourable
    end (frozenset() nominal, frozenset(ROWS) the worst case). Same speeds, order, stop rule and reasons for both."""
```

- [ ] **Step 1: Write the failing tests.** In `test_thermal_check.py`, the existing `_fake_ctx` tests exercise the single-set loop: pass `rows=frozenset(ROWS)` to every existing call (import `ROWS` from `srmapp.cooling`) and keep their assertions. Add `headroom_k` asserts: `_fake_ctx(req, 100.0)` → `60.0`; `170.0` → `-10.0`. In `test_thermal_stack.py` add, on `FakeCtx` with a `Requirements` (`continuous_power_w` set, `n_speeds=1`):
  - the 6/4-like case: nominal and factors chosen so that the analytic worst case exceeds the limit and the stack does not; `check_requirement(ctx, 1)` holds and `check_requirement(ctx, 1, frozenset(ROWS))` fails with `HOT_SPOT_ABOVE`; the stack `headroom_k` equals the analytic `limit - (h0 + stack)` within 1e-6 K.
  - an S4 failure gives `reason == NO_STROKE`, `which` set, `hot_c` nan.
  (`FakeCtx` needs `req` and the solver_for/load_at of Task 2; the check calls only those, `need` and `reaches`.)
- [ ] **Step 2: Run, expect failure.**
- [ ] **Step 3: Implement.** Keep one speed loop. Inside it use two local functions chosen by `rows`: `steady_hot(rpm, T) -> (hot_c | None for no stroke, start)` and `peak_hot(rpm, T, start) -> hot_c | None`; single set: today's solver/load code (start = the `Temperatures`), stack: `stack_steady` / `stack_peak` (start = the `StackPoint`). `ThermalRunaway` stays `HOT_SPOT_ABOVE`. Track `headroom_k = min(limit - hot)` over every hot spot appended. Docstring states the rule with `STACK_RULE`.
- [ ] **Step 4: Run** — `PYTHONPATH=src python -m pytest tests/app/test_thermal_check.py tests/app/test_thermal_stack.py -q` → PASS.
- [ ] **Step 5: Commit** — `git commit -am "feat(srmapp): rated check is the statistical stack; worst case on request"`

---

### Task 4: Stack rating (`rate_speed_stack`, `rate_context`, `Rating.worst`)

**Files:**
- Modify: `src/srmapp/thermal.py`, `src/srmapp/limits.py` (`gap_limit`)
- Test: `tests/app/test_thermal_stack.py`, `tests/app/test_thermal_rate.py` (slow; run once), `tests/app/test_thermal_check.py::test_check_matches_rating_8_6` (slow; run once)

**Interfaces:**
```python
def rate_speed(...)                       # signature and numbers unchanged
def rate_speed_stack(ctx, rpm: float, envelope_nm: float, start_nm: float | None
                     ) -> tuple[SpeedRating, dict[str, float]]:
    """rate_speed's search with f(T) = stack hot spot - limit (S6). Returns the rating and the row costs at the rated
    continuous torque ({} when it is 0). Hot spots are nominal + stack at the nominal location; rotor and bore
    temperatures are the nominal set's at that torque."""

@dataclass(frozen=True)
class Rating:
    nominal: tuple[SpeedRating, ...]
    rated: tuple[SpeedRating, ...]        # the statistical stack (S6)
    ...                                   # existing fields unchanged
    worst: tuple[SpeedRating, ...] = ()   # every row at its unfavourable end at once (S7); last field, default ()
```

- [ ] **Step 1: Refactor without changing numbers.** Move the bracket logic of `rate_speed` (zero-torque check, envelope check, continuous `_illinois`, start state, peak at envelope, peak at continuous, peak `_illinois`, the notes) into one private function that takes `steady(torque) -> (excess_k, state | None)`, `peak(torque, start_state) -> (excess_k, payload | None)` and the start rule; `rate_speed` becomes a wrapper with today's closures. Run `PYTHONPATH=src python -m pytest tests/app/test_thermal_rating_core.py -q` unmodified → PASS. Commit `refactor(srmapp): shared bracket search for the rating`.
- [ ] **Step 2: Write the failing test** for `rate_speed_stack` on `FakeCtx` (add `stack_top` returning `(top, False)` and `limit`): with the quadratic load the stack hot spot is `40 + A T² (1/G + K)`, `K = stack_k` of the per-row `(F[r] - 1)/G`, so the continuous rating is `sqrt((limit - 40) / (A (1/G + K)))`; assert within the bracket tolerance (`BRACKET_REL x envelope` in torque or `TOL_K` in hot spot, as the existing core tests do) and that the costs returned are at the returned continuous torque. Also: the stack rating lies between the nominal and the worst-case `rate_speed` results on the same fake.
- [ ] **Step 3: Implement** `rate_speed_stack` on the shared bracket (`steady` → `stack_steady`, `None` → `BIG_K`, `ThermalRunaway` → `BIG_K`; `peak` → `stack_peak`). In `rate_context`, per speed: the nominal and worst-case sets as today through `rate_speed` (the worst case keeps the fields, `keep=kept`), then `rate_speed_stack(ctx, rpm, ctx.stack_top(rpm, top)[0], start)`; `rated` gets the stack ratings, `worst` the all-rows ones; `shares` = `BudgetShare(row, rpm, cost)` for every row of `ROWS` from the stack costs (delete the old per-row re-solve loop; the "rated continuous torque is 0" note stays). Stress and gap closure take `worst[-1]` (rename `last`). Notes: add `f"rated set: {STACK_RULE}; liner and contact summed first; the worst case (every row at its unfavourable end at once) is computed beside"` and `"rotor stress, gap closure and the temperature map use the worst case"`; `ratings_notes(nominal, rated, worst)`. In `limits.gap_limit` use `(rating.worst or rating.rated)[-1]`.
- [ ] **Step 4: Run** — `PYTHONPATH=src python -m pytest tests/app -m "not slow" -k "thermal or limit" -q` → PASS; then once, slow, `PYTHONPATH=src python -m pytest tests/app/test_thermal_rate.py tests/app/test_thermal_check.py -m slow -q` (map builds, minutes) → PASS; fix asserts that assumed "rated = every row" (`test_thermal_rate.py` compares nominal ≥ rated: still true for the stack; add `worst` ≤ `rated` per speed within the bracket tolerance).
- [ ] **Step 5: Commit** — `git commit -am "feat(srmapp): rating follows the statistical stack, worst case beside"`

---

### Task 5: Evaluation, summary and version

**Files:**
- Modify: `src/srmapp/evaluate.py`, `src/srmapp/thermal_summary.py`, `src/srmapp/__init__.py` (0.18.0)
- Test: `tests/app/test_app_evaluate.py`, `tests/app/test_thermal_summary.py`

**Interfaces:**
```python
@dataclass(frozen=True)
class Evaluation:
    ...                                                   # existing fields unchanged, new ones last
    worst_check: "RequirementCheck | None" = None         # all-rows check of the winding thermal_check describes
    worst_continuous_kw_per_kg: float = _NAN              # as rated_*, from Rating.worst
    worst_peak_kw_per_kg: float = _NAN

# thermal_summary.summary(...) adds:
#   "worst": asdict(verdict(replace(rating, rated=rating.worst) if rating else None, worst_check, req)) | None
#   per speed in "shares": "stack_k": stack_k({row: k})
# summary(rating, check, req, n_rotor_poles, worst_check=None)
```

- [ ] **Step 1: Write the failing tests.** In `test_app_evaluate.py`'s mocked thermal loop (`check(ctx, n, rows=None)`): treat `rows == frozenset()` as nominal, `rows == frozenset(ROWS)` as worst case, `None` as the stack; assert the stack check decides feasibility, the worst-case check runs once for the chosen winding (and once for `checks[0]` when none holds), `ev.worst_check` is set, and `ev.error` holds one note with `STACK_RULE`, the stack headroom and the worst-case result. Patch `_rated_kw_per_kg` with `lambda *a: 1.0` already covers the worst fields. In `test_thermal_summary.py`: a rating with `worst` and a failing `worst_check` gives `summary["worst"]["text"]` starting with "✗", and shares liner 3, contact 4, iron 5 K at one speed give `stack_k` = sqrt(7² + 5²) for that speed.
- [ ] **Step 2: Run, expect failure.**
- [ ] **Step 3: Implement.** In `evaluate_stage2`'s thermal loop: `check = th.check_requirement(ctx, n_speeds)` (stack). When it holds: rate as today, then `worst = th.check_requirement(ctx, n_speeds, rows=frozenset(ROWS))`. When none holds: after the nominal check on `checks[0]`'s context, `worst = th.check_requirement(ctx, n_speeds, rows=frozenset(ROWS))`. Note text (one line):
  `f"rated check, {STACK_RULE}: {'holds' if held.holds else 'fails'} (least headroom {held.headroom_k:+.1f} K); worst case (every row at once): {'holds' if worst.holds else f'fails at {worst.rpm:.0f} rpm, {worst.reason}'} ({worst.headroom_k:+.1f} K)"` (nan prints as "nan K"; write "no hot spot" instead when nan). The existing "no winding holds the rated hot-spot limit" note keeps its wording and adds "(statistical stack)". Fill `worst_*_kw_per_kg` with `_rated_kw_per_kg(rating, req, field, mass, "worst")`. `thermal_summary.summary` gets `worst_check` and returns `worst` and `stack_k`; `srmweb.serialize` passes `ev.worst_check` (Task 6 wires it). Bump `__version__ = "0.18.0"`.
- [ ] **Step 4: Run** — `PYTHONPATH=src python -m pytest tests/app -m "not slow" -q` → PASS.
- [ ] **Step 5: Commit** — `git commit -am "feat(srmapp): evaluation carries the worst-case check beside the stack; srmapp 0.18.0"`

---

### Task 6: Web API and UI

**Files:**
- Modify: `src/srmweb/results.py`, `src/srmweb/serialize.py`, `src/srmweb/api.py` (`_EVALUATED`), `src/srmweb/__init__.py` (0.12.5), `web/package.json` (0.12.1), `web/openapi.json`, `web/src/api/schema.ts` (generated), `web/src/lib/thermal.ts`, `web/src/components/analysis/ThermalTab.tsx`, `web/src/report/template.ts`, `web/src/lib/cases.ts`, `web/src/lib/candidates.ts` (and the tables that list their columns, `CaseTable.tsx`, `CandidateTable.tsx`, only if they enumerate columns by hand)
- Test: `tests/web/test_web_results.py` (parity), `tests/web/test_web_thermal.py`, `web/src/lib/thermal.test.ts`, `web/src/components/analysis/ThermalTab.test.tsx`, `web/src/report/template.test.ts`, `web/src/lib/candidates.test.ts`

**Interfaces (response models):**
```python
class SpeedRatingOut(_Out):  ... worst_continuous_nm: F = None; worst_peak_nm: F = None; worst: SpeedDetailOut | None = None
class ThermalCheckOut(_Out): ... headroom_k: F = None
class SpeedSharesOut(_Out):  ... stack_k: F = None
class ThermalSummaryOut(_Out): ... worst: VerdictOut | None = None
class RatingOut(_Out): ... rule: str | None = None          # STACK_RULE; null for ratings stored before 0.18.0
class EvaluationOut(_Out): ... worst_check: ThermalCheckOut | None = None; worst_continuous_kw_per_kg: F = None; worst_peak_kw_per_kg: F = None
class CaseSummaryOut(_Out): ... worst_continuous_kw_per_kg: F = None; worst_peak_kw_per_kg: F = None
```
`rating_json` zips `nominal`, `rated`, `worst` (worst may be empty for old ratings: then the worst fields are None) and sets `rule` to `STACK_RULE` when `r.worst` is not empty. Old stored JSON without the new keys must still validate (all new fields default None).

UI (plain words, no codes, no blue):
- Thermal tab heading: `Thermal · rated: statistical stack (root-sum-square, linked rows summed) · class X, limit Y °C` when `rating.rule` is set, else today's text. Under the verdict, a second line `Worst case (every row at its unfavourable end at once): <worst verdict text>` when `summary.worst` exists.
- Per-speed table: two more columns "Worst cont (N·m)" and "Worst peak (N·m)".
- Curves (`curveSpec`): two more lines "Continuous, worst case" and "Peak, worst case" in the existing colours with `dash: "dashdot"`, drawn only when the values exist.
- Tornado heading: "Row costs at the rated continuous torque · stack S K (liner and contact summed)"; the temperature map caption says "worst case (every row at once)".
- Run report (`template.ts` thermal section): the same heading, worst verdict line, the two table columns and the stack line under the uncertainty table.
- Cases and candidate tables: "Worst-case continuous (kW/kg)" and "Worst-case peak (kW/kg)" next to the rated columns.

- [ ] **Step 1: Write the failing tests:** parity (automatic once the dataclass has the fields), `test_web_thermal.py` asserts `rating_json` carries `worst_continuous_nm`, `rule`, and an old `Rating` (worst `()`) gives None worst values; vitest: `curveSpec` returns 6 traces plus needs when worst values exist and 4 when they are null; ThermalTab renders the worst verdict line and the two columns; the report template contains "statistical stack (root-sum-square, linked rows summed)"; candidates expose the worst columns.
- [ ] **Step 2: Run, expect failure** — `PYTHONPATH=src python -m pytest tests/web -m "not slow" -q`; `cd web && npx vitest run`.
- [ ] **Step 3: Implement**, then regenerate: `PYTHONPATH=src python -m srmweb.openapi web/openapi.json && cd web && npm run gen:api`.
- [ ] **Step 4: Run** — the two commands of Step 2 plus `cd web && npm run build` → PASS.
- [ ] **Step 5: Commit** — `git commit -am "feat(web): show the statistical stack rating with the worst case beside; srmweb 0.12.5, web 0.12.1"`

---

### Task 7: Bike search report and the run scripts

**Files:**
- Modify: `src/srmapp/bike_search.py` (`design_line`, `DesignLine` reads nothing new, `ROWS`/`_cells`, `format_report`), `examples/rated_row_diagnosis.py` (row set `stack`, summary column), `examples/rating_memory_probe.py` (output fields), `examples/rating_timing.py` (sets)
- Test: `tests/app/test_bike_search*.py` (the report tests; find them with `grep -ln format_report tests/app`)

- [ ] **Step 1: Write the failing tests:** `design_line` carries `worst_continuous_kw_per_kg`, `worst_peak_kw_per_kg`, `worst_holds`, `thermal_headroom_k`, `worst_headroom_k`; the report table has the columns "worst-case continuous kW/kg" and "worst-case peak kW/kg" right after the rated ones, and a line written by srmapp 0.17.0 (no worst keys) renders "–" there.
- [ ] **Step 2: Run, expect failure.**
- [ ] **Step 3: Implement.** `format_report`'s per-winner sentence adds "worst case a / b kW/kg". Diagnosis script: `row_sets` gets `"stack": None` (choice `stack` in `--rows`), `check_requirement(ctx, args.n_speeds, rows)` already passes it; record `headroom_k` from `c.headroom_k` for every set (keep the old computation only as a fallback when nan); the summary table gets a `stack` column after `all`. Probe: add `worst_continuous_kw_per_kg`, `worst_peak_kw_per_kg`, `thermal_check` (holds, reason, rpm, headroom_k) and `worst_check` (same) to its JSON. Timing script: its `speeds` list records the sets `nominal`, `rated` (stack: continuous and peak only) and `worst` (with the coefficients as today).
- [ ] **Step 4: Run** — `PYTHONPATH=src python -m pytest tests/app -m "not slow" -k bike -q` → PASS; `PYTHONPATH=src python examples/rated_row_diagnosis.py --help` runs.
- [ ] **Step 5: Commit** — `git commit -am "feat(srmapp): bike search report and run scripts show the worst case beside the stack"`

---

### Task 8: PR and CI

- [ ] **Step 1:** Run the full fast suite and the web checks (Global Constraints). Run `python tools/engine_digest.py` (no `--update`): the digest must be unchanged (no engine code touched).
- [ ] **Step 2:** Push `rss-rated-stack`, open the PR (title "Rated thermal check as a statistical stack (srmapp 0.18.0)", body: rule S1 to S7, O1, test summary, the acceptance still to run). Wait for CI green; fix failures at their cause.

---

### Task 9: Acceptance runs (controller, LattePanda, hours)

Run from the worktree with `PYTHONPATH=src:tests`, each in `systemd-run --user --scope -p MemoryHigh=20G -p MemoryMax=24G`, caches in `cache-bike` (the maps of `runs/bike-smoke-stack` are there).

- [ ] **Step 1: Check the stack on the finalists' windings** (same windings as F1/F2): `python -u examples/rated_row_diagnosis.py runs/bike-smoke-stack/setups/*.srm-setup.json --out-dir runs/rated-row-diagnosis-rss --cache-dir cache-bike --rows stack all`. Expected: the 6/4 30x1 @ 136.1 A holds under the stack with least headroom near +16 K (F1) and fails the worst case near −9 K. **Stop and report** if the 6/4 stack headroom is negative or more than 5 K from 46.0 − 29.8 at the same speed (non-additive costs or a wrong group); the 8/6 result is the O1 evidence either way.
- [ ] **Step 2: Evaluate both finalists in full** (the web Evaluate path, rating included when the stack holds): `python -u examples/rating_memory_probe.py runs/bike-smoke-stack/setups/<each>.srm-setup.json --cache-dir cache-bike --every 25 --json runs/rss-acceptance/<id>.json`. Record status, feasibility, rated and worst-case kW/kg, both checks, seconds, peak RSS.
- [ ] **Step 3: Rating time** for the estimate budget: `python examples/rating_timing.py --preset screening --json docs/validation/rss_rating_screening.json` (fresh cache). `RATING_BUDGET_S["screening"]` = measured x 1.25; `full` and `reference` = present values x (measured / 3297.7), labelled scaled (Task 10 edits them, with the pinning test).
- [ ] **Step 4:** Write `docs/validation/rss_rated_stack.json`: the per-winding stack and worst-case verdicts and headrooms of Step 1, the Step 2 records, the Step 3 time and the srmapp version.

Expected cost (planning estimate, to be replaced by Step 3): the stack check per winding about 10 to 18 min (F4: the nominal plus every single row); the stack rating needs about 4 strokes per bracket point (nominal plus the three torque rows) where a single set needs 1, and up to 11 transients per peak point, so a full rating takes about 2.5 to 3 times today's (the 8/6 screening rating 3298 s becomes about 8000 to 10000 s); the deleted share loop saves about 4 strokes per speed.

---

### Task 10: Budgets, records, docs, merge

**Files:**
- Modify: `src/srmweb/cases.py` (`RATING_BUDGET_S` and its comment) and its pinning test; `docs/r5-thermal-results.md` (rule section and acceptance); `docs/bike-v1-gates-results.md` (finalists under the stack, worst case beside); `docs/superpowers/specs/2026-09-28-srm-core-engine-design.md` §11 (owner decision 2026-12-04, and O1 as answered or open in §10); `CLAUDE.md` (srmapp 0.18.0; R5 item 8 "nominal and rated (every row unfavourable)" becomes "nominal, rated (statistical stack (root-sum-square, linked rows summed), S1 to S7) and worst (every row unfavourable)"; `evaluate_stage2` paragraph: the check is the stack, `worst_check` beside; the rating-time sentence with the Task 9 number)
- Create: `docs/reports/bike-v1-rss-stack.md` from `docs/reports/TEMPLATE.md`, and its row in `docs/reports/README.md`

- [ ] **Step 1:** Budgets and test from the Task 9 time; fast suite green; commit, push, CI green, merge the PR (merge commit), push main.
- [ ] **Step 2:** Step report and README row (after CI is green), results docs, spec §11, CLAUDE.md: Markdown only, straight to main.
- [ ] **Step 3:** Notion (owner rules): project history page (section and dated milestone row for the merge), Tracker (this item Done only when merged with CI green, records in the repo and the project doc; O1 as a "Waiting on owner" row with a Rank if the owner has not answered), Roadmap row, the progress page lead and "Path to the bike motor", the wiki Owner summary: plain words, at most 5 lines, the accuracy statement "statistical stack (root-sum-square, linked rows summed)" against the 10 to 15 % target, and both finalists' rated and worst-case results.
