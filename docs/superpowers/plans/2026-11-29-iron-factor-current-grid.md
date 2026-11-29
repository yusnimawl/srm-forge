# Iron-loss factor at high power and current-limit grid: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking. Implementers: Sonnet. Reviewers: Opus.

**Goal:** Close Tracker rank 11.5 (the rated iron factor must cover Kiyota's measured high-power ratios) and rank 11.7 (the coarse current-limit grid of `min_copper_stroke`) before the bike search.

**Architecture:** (1) `min_copper_stroke` keeps its 8 coarse current-limit levels and adds a fine pass of `N_REFINE - 1` levels inside the bracket below the lowest feasible coarse level. (2) The rated iron factor gets two curves: the current `K_IRON_HI` for single-pulse strokes, and a new `K_IRON_HI_CONTINUOUS` for continuous-conduction strokes (`StrokeTrace.psi_on > 0`). The rating picks the curve per stroke. (3) A LattePanda re-run of Kiyota sets the final values of the curves by a fixed rule, and a fast test checks that the curves cover every recorded ratio.

**Tech stack:** Python 3.12, numpy, pytest. No new dependency.

**Spec:** this plan and the Tracker rows "Iron-loss factor at high power" (rank 11.5) and "Current-limit grid for continuous strokes is coarse" (rank 11.7). Evidence: `docs/r3-loss-results.md` (sections "Kiyota 18/12" and "Continuous-conduction points"), `docs/validation/kiyota_cc_16p3.json`, `kiyota_cc_15p5.json`.

## Decisions made in this plan (with the evidence)

**D1. Current-limit grid: coarse 8 plus an edge refinement, not a finer uniform grid.** Read-only probe on the cached Kiyota `full` maps (`cache-kiyota/`, planner session 2026-11-29). Reference: 192 uniform levels.

| Point (yoke 16.3 / 15.5 mm) | 8 levels | 8 + 7 edge levels | levels | time per call |
|---|---|---|---|---|
| (b) 113 N·m, 8700 r/min | +16.0 % / +15.5 % | +0.9 % / +0.8 % | 15 | 3.6 s (8 levels: 1.8 s) |
| f7 99 kW | +3.3 % / +3.3 % | +1.0 % / +1.0 % | 15 | 3.7 s |
| f5 30 kW at 15.5 mm | - / +15.2 % | - / 0.0 % | 15 | 3.2 s |
| a, c, f1, f6 | at most +0.4 % | at most +0.2 % | 15 | 1.2 to 3.7 s |

Uniform grids at (b), 16.3 mm: 24 levels +5.1 %, 48 levels +1.5 % (10.3 s per call), 96 levels +1.0 % (20.5 s). The edge refinement reaches the 48-level accuracy at a third of its cost. The optimum sits at the lowest current limit that still reaches the torque, so the refinement goes there. Also: the f5 15.5 mm "continuous" stroke of 2026-11-27 was a grid artefact. With the fine levels it is a 33.2 A stroke (38.3 A before).

**D2. The iron factor depends on the conduction mode, not only on frequency.** All 2026-11-27 ratios, measured "iron and other" over model iron, both yokes and both stroke variants:

| Conduction | f_e | Points | Ratio range | Current curve | Covered |
|---|---|---|---|---|---|
| single pulse | 554 Hz | a | 3.01 to 3.17 | 3.2 | yes |
| single pulse | 1500 Hz | c | 2.72 to 2.91 | 3.2 | yes |
| single pulse | 2780 Hz | f1 to f5 | 4.95 to 6.96 | 7.0 | yes |
| continuous | 1740 Hz | b | 9.26 to 10.23 | 3.91 | no |
| continuous | 2780 Hz | f6, f7 (and f5 at 15.5 mm) | 6.49 to 12.83 | 7.0 | no |

A curve that depends only on frequency cannot cover (b) at 1740 Hz (10.2) and (c) at 1500 Hz (2.9) without putting 9 to 10 on every light-load stroke. That would be about 3x pessimistic on the bike's continuous cruise. Every single-pulse point is under the current curve, and every continuous point is above it. So:

- `K_IRON_HI` (single pulse) stays `((1500.0, 3.2), (2780.0, 7.0))` unless the re-run (Task 3) puts a single-pulse ratio above it.
- New `K_IRON_HI_CONTINUOUS`, provisional `((1740.0, 10.3), (2780.0, 13.0))`. The final values come from Task 3 by rule R below. It is flat outside its points: below 1740 Hz there is no continuous measurement, so the 1740 Hz value is held there (safe side, with a note); above 2780 Hz the value is held as the single-pulse curve is now.
- A continuous stroke never gets less than a single pulse at the same frequency: `k_iron_hi(f, continuous=True) = max(single(f), continuous(f))`.

**Rule R (Task 3):** each curve point is the largest ratio, rounded up to 0.1, over every stroke of both yokes and both variants in the re-run JSONs with that conduction mode at that frequency. For the single-pulse 1500 Hz point, the points at or below 1500 Hz (a, c) count. This is the same rule that gave 3.2 (3.170 rounded up). The ratio includes stray and AC copper loss (not separated in the source), and the rating also adds the model's own AC copper in wire mode. That double count errs on the safe side and is noted.

**Accuracy against the owner's 10 to 15 % target.**
- Current grid: the least-copper RMS current was up to 16 % above the converged value (b, f5). After the change it is within 1.0 % on all 14 Kiyota rows, so it is inside the target. Cost: about 2x per `min_copper_stroke` call (about +1.8 s per stroke). On a 214-stroke 8/6 rating that is an estimated +10 to 15 % (Task 4 measures it).
- Iron factor: at the high-power continuous points the rated iron heat was 38 to 42 % of the measured value at (b) (3.91 against 9.3 to 10.2) and 55 to 71 % at 2780 Hz (7.0 against 9.9 to 12.8). That is the unsafe side and far outside the target. After the change it is 100 % or more of the measured value at every point. The largest over-estimate is about +31 % at the 59 kW point (13.0 against 9.9). The nominal model iron loss is still 3 to 13 times below the measured value. The cause (stray, AC copper, coefficients at high frequency) is not separated, so the nominal is outside the target and stays an open finding.

## Global constraints

- srmapp 0.13.0 becomes 0.14.0: the stroke choice and the rated numbers change, so `bike_search` resume keys and stored evaluations must not mix (`src/srmapp/__init__.py`, `pyproject.toml` of srmapp if it has one; check `grep -rn "0.13.0" src/srmapp pyproject.toml`). srmcore, srmweb and `web/` stay at their versions unless Task 4 changes `RATING_BUDGET_S` (then srmweb 0.12.3 becomes 0.12.4).
- No change to srmcore (engine digest and `ENGINE_REVISION` unchanged).
- Worktree runs: `PYTHONPATH=src` (shared `.venv` imports the main checkout otherwise). Ad-hoc scripts that build maps need `if __name__ == "__main__":`.
- The Kiyota cache is `/home/server/srm-forge/cache-kiyota` (not under /tmp). Delete it only after Task 3's JSONs are committed (owner, 2026-11-28).
- Comments describe the code as it is, not the plan history. Writing style: `docs/writing-plan.md`.
- Markdown-only changes may go straight to main; this branch has code, so it merges by PR with CI green.

## Review focus

1. Lowest feasible coarse level is k = 1: the refinement bracket is (0, L1]. Expected: fine levels j/N_REFINE x L1 are tried (Task 1 test `test_refine_bracket_from_zero`).
2. No coarse level reaches the torque: returns None, no fine pass (existing `test_min_copper_stroke` `is None` assertion stays).
3. A continuous stroke in the nominal set (no `iron` row): factor 1.0, not the continuous curve (Task 2 test).
4. A continuous stroke above 2780 Hz: held at the last continuous value, with the "no measurement above" note (Task 2 test).
5. `shaft_top` must use the factor of the stroke it got (a continuous stroke at the EM top), not the single-pulse factor (Task 2 test `test_shaft_top_uses_continuous_factor`).

---

### Task 1: Edge refinement of the current-limit grid

**Files:**
- Modify: `src/srmapp/drive/envelope.py` (constants near line 24, `min_copper_stroke` at line 359)
- Test: `tests/app/test_drive_continuous.py`

**Interfaces:**
- Produces: `min_copper_stroke(result, machine, bus_voltage, resistance, rpm, torque_nm, *, n_limits: int = 8, n_refine: int = N_REFINE, n_theta=N_THETA, n_on=N_ON, n_off=N_OFF) -> StrokeTrace | None`, and `N_REFINE = 8` (module constant). `n_refine=1` gives exactly the old 8-level result.

- [ ] **Step 1: Write the failing tests** (in `tests/app/test_drive_continuous.py`; `MAP = synthetic_map(n_angles=24)`, `MACHINE`, `drive` as in the module)

```python
def test_refined_grid_is_near_a_fine_uniform_grid():
    rpm, volts = 40000.0, 100.0                     # continuous strokes; the 8-level grid is 20 % high at half the top
    top = drive.envelope(MAP, MACHINE, volts, 0.1, [rpm]).torque[0]
    target = 0.5 * top
    coarse = drive.min_copper_stroke(MAP, MACHINE, volts, 0.1, rpm, target, n_refine=1)
    fine = drive.min_copper_stroke(MAP, MACHINE, volts, 0.1, rpm, target, n_limits=96, n_refine=1)
    s = drive.min_copper_stroke(MAP, MACHINE, volts, 0.1, rpm, target)
    assert coarse.i_rms > 1.03 * fine.i_rms          # the test has teeth
    assert s.i_rms <= coarse.i_rms * (1 + 1e-12)     # the fine pass only adds candidates
    assert s.i_rms <= 1.03 * fine.i_rms and s.torque_avg >= target and s.valid


def test_refine_bracket_from_zero(monkeypatch):
    seen = []
    real = drive._tables
    monkeypatch.setattr(drive, "_tables", lambda r, p, lim, n: seen.append(lim) or real(r, p, lim, n))
    drive.min_copper_stroke(MAP, MACHINE, 400.0, 0.1, 1500.0, 0.02)    # 2.5 A (k = 1) reaches 0.0239 N·m
    top = float(MAP.currents[-1])
    assert seen[:8] == pytest.approx([k / 8 * top for k in range(1, 9)])
    assert seen[8:] == pytest.approx([j / drive.N_REFINE * top / 8 for j in range(1, drive.N_REFINE)])
```

(Planner check on this map: at 0.02 N·m the coarse best is the 17.5 A level, and the 2.5 A level is feasible. So the fine pass runs from 0 even when the best level is higher.)

- [ ] **Step 2: Run them and see them fail**

Run: `PYTHONPATH=src .venv/bin/python -m pytest tests/app/test_drive_continuous.py -k "refine" -v`
Expected: FAIL (`unexpected keyword argument 'n_refine'`).

- [ ] **Step 3: Implement**

Move the per-level body of the loop into a local `try_limit(limit)` that updates `best` (same code as now). Run it for `k/n_limits * top_current`, k = 1..n_limits. Then, if any level was feasible, take `k_star`, the lowest feasible k. Run `try_limit` for `lo + j/n_refine * (top_current/n_limits)`, j = 1..n_refine-1, with `lo = (k_star - 1)/n_limits * top_current`. Keep the order coarse first, then fine. Ties keep the earlier candidate (strict `<` as now), so `n_refine=1` is bit-for-bit the old function. Constant comment: `N_REFINE = 8   # fine levels per coarse step below the lowest feasible limit: 15 levels keep the least-copper RMS within 1 % of 192 uniform levels on Kiyota (docs/r3-loss-results.md)`. Docstring: add one sentence on the fine pass.

- [ ] **Step 4: Run the drive tests**

Run: `PYTHONPATH=src .venv/bin/python -m pytest tests/app/test_drive_continuous.py tests/app/test_drive_tail.py tests/app/test_efficiency_map.py tests/app/test_thermal_drag.py -v`
Expected: all PASS. If a test with a pinned number fails because the stroke is now better, give the old and new values to the reviewer before you change the literal.

- [ ] **Step 5: Commit**

```bash
git add src/srmapp/drive/envelope.py tests/app/test_drive_continuous.py
git commit -m "drive: refine the current-limit grid below the lowest feasible level"
```

### Task 2: Iron factor per conduction mode

**Files:**
- Modify: `src/srmapp/cooling.py` (`K_IRON_HI`, `k_iron_hi` lines 25-33, `Coefficients` line 117, notes line 213, return line 243)
- Modify: `src/srmapp/thermal.py` (`shaft_top` line 345, `load_at` lines 371 and 388, notes lines 520-521)
- Modify: `src/srmapp/thermal_summary.py` (`iron_band` line 118)
- Test: `tests/app/test_cooling.py`, `tests/app/test_thermal_drag.py`, `tests/app/test_thermal_summary.py`

**Interfaces:**
- Consumes: `StrokeTrace.psi_on` (0 for a single pulse).
- Produces: `K_IRON_HI_CONTINUOUS = ((1740.0, 10.3), (2780.0, 13.0))` (provisional, Task 3 sets the final values); `k_iron_hi(f_elec_hz: float, continuous: bool = False) -> float`; `Coefficients.iron_factor_continuous: float` (1.0 when the `iron` row is nominal); `srmapp.thermal.iron_factor(coeffs, trace) -> float` (`coeffs.iron_factor_continuous if trace.psi_on > 0 else coeffs.iron_factor`).

- [ ] **Step 1: Write the failing tests**

In `tests/app/test_cooling.py`, extend `test_iron_row_follows_frequency` (keep its current lines):

```python
    assert k_iron_hi(1000.0, continuous=True) == 10.3 and k_iron_hi(1740.0, continuous=True) == 10.3
    assert k_iron_hi(2780.0, continuous=True) == 13.0 and k_iron_hi(10_000.0, continuous=True) == 13.0
    assert all(k_iron_hi(f, continuous=True) >= k_iron_hi(f) for f in range(0, 4000, 50))
    assert K_IRON_HI_CONTINUOUS[-1][0] == K_IRON_HI[-1][0]      # the frequency limit reads one end
    assert co().iron_factor_continuous == 1.0
    assert co(u={"iron"}).iron_factor_continuous == pytest.approx(k_iron_hi(f, continuous=True))
```

(import `K_IRON_HI`, `K_IRON_HI_CONTINUOUS` from `srmapp.cooling`).

In `tests/app/test_thermal_drag.py`: `make(monkeypatch, iron_w=IRON_W, torque_avg=..., psi_on=0.0)` puts `psi_on=psi_on` on the trace namespace, and `ctx.at` gives `iron_factor_continuous=IRON_CC if "iron" in rows else 1.0` with `IRON_CC = 5.0`. New tests:

```python
def test_continuous_stroke_takes_the_continuous_factor(monkeypatch):
    ctx, asked, heats = make(monkeypatch, psi_on=0.1)
    ctx.load_at(RPM, frozenset(ROWS))(2.0)
    assert asked[1] == pytest.approx((2.0 + (IRON_W * IRON_CC + MECH[True]) / OMEGA) * FACTOR)
    assert heats[0][8] == IRON_CC


def test_continuous_stroke_nominal_set_is_factor_one(monkeypatch):
    ctx, _, heats = make(monkeypatch, psi_on=0.1)
    ctx.load_at(RPM, frozenset())(2.0)
    assert heats[0][8] == 1.0


def test_shaft_top_uses_continuous_factor(monkeypatch):
    ctx, _, _ = make(monkeypatch, psi_on=0.1)
    top, fell_back = ctx.shaft_top(RPM, frozenset(ROWS), 10.0)
    assert not fell_back
    assert top == pytest.approx((10.0 / FACTOR - (IRON_W * IRON_CC + MECH[True]) / OMEGA) * (1 - th.DRAG_TOL))
```

In `tests/app/test_thermal_summary.py` `test_iron_band_spans_the_rated_speeds`: the band is (lowest single-pulse factor, highest continuous factor) over the rated speeds, so the literals become `(3.2, 10.3)` for 6 poles, `(pytest.approx(3.4969, abs=1e-4), 13.0)` for 48 poles, and `[3.2, 10.3]` in the summary.

- [ ] **Step 2: Run them and see them fail**

Run: `PYTHONPATH=src .venv/bin/python -m pytest tests/app/test_cooling.py tests/app/test_thermal_drag.py tests/app/test_thermal_summary.py -v`
Expected: FAIL (import error on `K_IRON_HI_CONTINUOUS`).

- [ ] **Step 3: Implement**

- `cooling.py`: add the constant under `K_IRON_HI`. Its comment says: measured "iron and other" over model iron at the Kiyota continuous-conduction points, (b) at 1740 Hz and the 59 and 99 kW points at 2780 Hz; held below 1740 Hz (no continuous point below it) and above 2780 Hz. `k_iron_hi` takes `continuous` and returns `max(single, continuous)` when it is true. `Coefficients` gets `iron_factor_continuous: float` after `iron_factor`; set it in the return. When `u("iron")` and `f_elec < K_IRON_HI_CONTINUOUS[0][0]`, add the note `f"continuous-conduction iron factor below {K_IRON_HI_CONTINUOUS[0][0]:.0f} Hz held at its first measured value"`.
- `thermal.py`: add the public `iron_factor(coeffs, trace)`. Use it in `shaft_top` (`s[0]` is the trace), in the `need` line of `load_at`, and in the `point_heat` call. Change the rate note to name both curves: `"iron loss rated at x3.2 up to 1500 Hz rising to x7 at 2780 Hz for single-pulse strokes, and x10.3 to x13 for continuous-conduction strokes (K_IRON_HI, K_IRON_HI_CONTINUOUS)"`, built from the constants as now.
- `thermal_summary.iron_band`: `min(k_iron_hi(f))`, `max(k_iron_hi(f, continuous=True))` over the rated speeds. Docstring: "the band the rated set can use".
- Check the other users of `K_IRON_HI`: `limits.frequency_limit` (unchanged, both curves end at 2780 Hz) and `tests/kiyota_thermal.py` (single-pulse factor at 1500 Hz, unchanged).

- [ ] **Step 4: Run the app tests that touch the factor**

Run: `PYTHONPATH=src .venv/bin/python -m pytest tests/app/test_cooling.py tests/app/test_thermal_drag.py tests/app/test_thermal_summary.py tests/app -k "thermal or cooling or limits" -m "not slow" -v`
Expected: all PASS.

- [ ] **Step 5: Commit**

```bash
git add src/srmapp/cooling.py src/srmapp/thermal.py src/srmapp/thermal_summary.py tests/app/test_cooling.py tests/app/test_thermal_drag.py tests/app/test_thermal_summary.py
git commit -m "cooling: continuous-conduction iron factor from the Kiyota high-power points"
```

### Task 3: Kiyota re-run, grid record, final curve values (LattePanda)

**Files:**
- Create: `examples/current_grid_check.py` (grid record; reuses `examples/kiyota_losses_check.py`)
- Create: `docs/validation/kiyota_grid_16p3.json`, `kiyota_grid_15p5.json` (loss re-run), `docs/validation/kiyota_current_grid.json` (grid record)
- Create: `tests/app/test_iron_factor_kiyota.py`
- Modify: `src/srmapp/cooling.py` (final curve values), the Task 2 test literals if the values move

**Interfaces:**
- Consumes: Task 1 `min_copper_stroke(..., n_limits, n_refine)`; Task 2 `k_iron_hi(f, continuous)`.

- [ ] **Step 1: Write `examples/current_grid_check.py`**

CLI: `PYTHONPATH=src:tests:examples python examples/current_grid_check.py --cache-dir DIR --json PATH`. For both yokes (16.3 and 15.5 mm), build the map as `kiyota_losses_check.run` does (`k18.design`, `build_map(..., cache_dir)`, `with_end_winding` at 1.5). For each point a, b, c, f1 to f7, time `min_copper_stroke` at the measured torque for (n_limits 8, n_refine 1), (8, N_REFINE) and (192, 1). Record `i_rms`, `torque_avg`, `current_limit`, `psi_on` and seconds for each. Write `{yoke: {point: {"coarse": ..., "refined": ..., "reference": ...}}}`. Put the code under `if __name__ == "__main__":`. No FE solve: the maps are cached.

- [ ] **Step 2: Run the grid record**

Run: `cd /home/server/srm-forge && PYTHONPATH=src:tests:examples .venv/bin/python -u examples/current_grid_check.py --cache-dir /home/server/srm-forge/cache-kiyota --json docs/validation/kiyota_current_grid.json`
Expected: at (b), both yokes, `refined.i_rms` is within 3 % of `reference.i_rms` (probe: +0.9 % and +0.8 %). This is the Done-when of rank 11.7. About 20 min.

- [ ] **Step 3: Re-run the Kiyota loss check**

Run both, one after the other (memory):
`PYTHONPATH=src:tests .venv/bin/python -u examples/kiyota_losses_check.py --preset full --cache-dir /home/server/srm-forge/cache-kiyota --json docs/validation/kiyota_grid_16p3.json`
`PYTHONPATH=src:tests .venv/bin/python -u examples/kiyota_losses_check.py --preset full --stator-yoke 0.0155 --cache-dir /home/server/srm-forge/cache-kiyota --json docs/validation/kiyota_grid_15p5.json`
Expected: single-pulse rows as before (within 0.5 %). (b), f7 and the 15.5 mm f5 rows change. Also check whether the (b) "current" variant now lands within 0.5 % of 130 A (`RMS_TOL`). Record yes or no; a no is reported, not fixed here. Strokes that are not cached run FE solves. Allow some hours; run under `systemd-run --user --scope` as the bike search guide does if the session can be lost.

- [ ] **Step 4: Write the coverage test**

`tests/app/test_iron_factor_kiyota.py`:

```python
import json
from pathlib import Path

import pytest

from srmapp.cooling import k_iron_hi

DATA = Path(__file__).resolve().parents[2] / "docs" / "validation"
ROWS = [(f.name, p["name"], v, p["f_elec_hz"], c["conduction"], c["ratio_measured_over_model"])
        for f in sorted(DATA.glob("kiyota_grid_*.json")) for p in json.loads(f.read_text())["points"]
        for v in ("torque", "current") if (c := p.get(v))]


def test_records_exist():
    assert {r[4] for r in ROWS} == {"single pulse", "continuous"}


@pytest.mark.parametrize("row", ROWS, ids=lambda r: f"{r[0]}-{r[1]}-{r[2]}")
def test_rated_factor_covers_measured_ratio(row):
    _, _, _, f, conduction, ratio = row
    assert k_iron_hi(f, continuous=conduction == "continuous") >= ratio
```

- [ ] **Step 5: Set the final curve values by rule R**

Compute each curve point from the two `kiyota_grid_*.json` files (largest ratio per conduction and frequency, rounded up to 0.1; for the single-pulse 1500 Hz point use the points at or below 1500 Hz). Put the values in `K_IRON_HI` and `K_IRON_HI_CONTINUOUS`. Update the Task 2 literals (`test_cooling.py`, `test_thermal_summary.py`) and the rate note if the values moved. If `K_IRON_HI` moves, also re-check `tests/kiyota_thermal.py` (gate V4 divides by `k_iron_hi(1500)`) and say so in the commit message.

- [ ] **Step 6: Run the tests**

Run: `PYTHONPATH=src .venv/bin/python -m pytest tests/app/test_iron_factor_kiyota.py tests/app/test_cooling.py tests/app/test_thermal_summary.py -v`
Expected: all PASS.

- [ ] **Step 7: Commit**

```bash
git add examples/current_grid_check.py docs/validation/kiyota_grid_16p3.json docs/validation/kiyota_grid_15p5.json docs/validation/kiyota_current_grid.json tests/app/test_iron_factor_kiyota.py src/srmapp/cooling.py tests/app/test_cooling.py tests/app/test_thermal_summary.py
git commit -m "Kiyota re-run with the refined grid; iron factor curves set from it"
```

### Task 4: Rating time, version, docs (LattePanda)

**Files:**
- Modify: `src/srmapp/__init__.py` (0.14.0, plus any other srmapp version pin `grep` finds)
- Create: `docs/validation/rating_iron_grid_screening.json`
- Modify: `src/srmweb/cases.py` `RATING_BUDGET_S` (only if Step 2's rule says so; then srmweb 0.12.4)
- Modify: `docs/r3-loss-results.md`, `docs/bike-v1-gates-results.md` (rating time line), `CLAUDE.md`
- Create: `docs/reports/bike-v1-iron-grid.md` (from `docs/reports/TEMPLATE.md`), row in `docs/reports/README.md`

- [ ] **Step 1: Bump srmapp to 0.14.0** and run `PYTHONPATH=src .venv/bin/python -m pytest -m "not slow" tests/app -q`. Expected: PASS. Commit.

- [ ] **Step 2: Time the 8/6 screening rating**

Run: `PYTHONPATH=src:tests .venv/bin/python examples/rating_profile.py --json docs/validation/rating_iron_grid_screening.json` (the same script and case as `rating_speedup_screening.json`, 3298 s).
Rule: if `rating_s` differs from 3297.7 s by more than 5 %, set `RATING_BUDGET_S["screening"]` to measured x 1.25, scale full and reference by measured / 3297.7, and bump srmweb to 0.12.4. Otherwise leave them. Record the time either way.

- [ ] **Step 3: Docs**

- `docs/r3-loss-results.md`: a new section "Refined current-limit grid and conduction-mode iron factor (2026-11-29)" with the D1 table (from `kiyota_current_grid.json`), the re-run ratios (from `kiyota_grid_*.json`), the final curves and rule R, the accuracy lines from this plan with the final numbers, and whether the (b) current variant now lands. Change the "Open item: the current-limit grid" and "Changing `K_IRON_HI` is not in this plan" paragraphs so they point to this section.
- `docs/bike-v1-gates-results.md`: one line with the new rating time.
- `CLAUDE.md`: in the `srmapp.cooling` text replace "iron loss x `k_iron_hi(f)`, the Kiyota 18/12 measured-over-model curve: 3.2 ... held above with a note" with both curves and the per-stroke choice. Add `min_copper_stroke`'s fine pass (`N_REFINE`) to the continuous-conduction paragraph. Change srmapp 0.13.0 to 0.14.0 where the current version is stated.
- Report `docs/reports/bike-v1-iron-grid.md` (Goal, What shipped, Results, Decisions, Open after this step, Evidence), with a README row (PR number filled in at merge).

- [ ] **Step 4: Fast suite and PR**

Run: `PYTHONPATH=src .venv/bin/python -m pytest -m "not slow" -q`. Expected: PASS. Push the branch `iron-factor` and open a PR. Merge after CI is green. Then delete `cache-kiyota/` (owner, 2026-11-28) and update the Notion project doc, the Tracker rows 11.5 and 11.7 (Done only when the Done-when holds), the progress page lead and the wiki Owner summary.

## Open after this plan

- The nominal iron loss stays 3 to 13 times below Kiyota's "iron and other". No cited split of stray and AC copper exists.
- The continuous factor below 1740 Hz is a held value with no measurement behind it (safe side).
- Mutual coupling under continuous conduction is still not modelled. Bike motor v1 part 4 measures it on the winner.
