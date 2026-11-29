# Loss-Only Bike Search and Winner Export Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A bike search mode that ranks designs by EM peak kW/kg and shows a continuous-loss heat proxy (W/kg) without a thermal rating, rates only the top finalists per (ratio, cooling), and writes the finalists and the winner as `*.srm-setup.json` files (Tracker 11.85 and 11.86).

**Architecture:** `ThermalContext` gets the loss-torque loop of `load_at` as its own method, and a new `loss_proxy` reads the copper, iron and mechanical loss of the stroke that covers the required continuous shaft torque at each rating speed from the base speed up, in the rated set. `evaluate_stage2(loss_only=True)` runs that proxy instead of the rating. `bike_search` runs the loss-only search for every run key of a ratio, then rates the top `finalists` designs per cooling with `srmapp.case.evaluate_design` (the path the web app uses when the owner presses Evaluate on the exported file), and the existing winner rule runs over the rated finalists. The setup file is written by a new `srmapp.case.setup_document`, pinned equal to the web export by a test.

**Tech Stack:** Python 3.12, pydantic, numpy, pytest with the map, the scan and the strokes mocked. No new dependency.

**Spec:** Tracker rows 11.85 and 11.86 ("srm-forge progress"); the winner rule is `recommended` / `margin_sensitive` / `recommendation` / `search_notes` in `src/srmapp/pipeline.py`; the setup format is `srmweb.setup.SetupFile` and `setup_from_case`; the run guide is `docs/bike-search.md`.

## Global Constraints

- Layering: `srmapp` never imports `srmweb` (`tests/app/test_app_layering.py`). The setup document is built in `srmapp`; only tests import `srmweb`.
- Correctness over speed: the proxy uses the same strokes, iron factor (`iron_factor(coeffs, trace)`, which picks `k_iron_hi(f)` or `K_IRON_HI_CONTINUOUS`), torque factor and mechanical band as the rated set. No setting is lowered to save time.
- The default search (`SearchSettings()`, `thermal=True`) and the web app keep their numbers and behaviour exactly. Every new field has a default that gives the old result.
- A resumed `run` evaluates and rates exactly what an uninterrupted run would. A line is written only for a finished evaluation (status not `"cancelled"`) while `stop()` is false.
- JSON lines hold no NaN (`allow_nan=False`); non-finite values are `null`.
- Versions: srmapp 0.14.0 to 0.15.0. srmcore 0.8.0, srmweb 0.12.3 and `web/` 0.12.0 stay.
- Worktree runs: `PYTHONPATH=src /home/server/srm-forge/.venv/bin/python -m pytest ...`. Scripts that build maps need `if __name__ == "__main__":`.
- Comments describe the code as it is. Docs follow `docs/writing-plan.md`; owner text uses plain names, at most 5 lines per section, and states accuracy against the 10 to 15 % target.
- Fast-test cost: no new test builds a map, a mesh or a stroke. Name the covering test files per task; do not run the whole `tests/app` suite per task (about 35 min), only at Task 6.

## Decisions (builder, 2026-11-30)

1. **Ranking metric:** `em_peak_kw_per_kg` = the lowest envelope power over the speed grid from the base speed up / mass (the same min-from-base rule as `rated_peak_kw_per_kg`). It is air-gap power with the `J_SCREEN` RMS screen, no iron, windage or friction loss. On the 8/6 case the shaft rating was 10.1 to 11.8 % lower (`docs/bike-v1-gates-results.md`). The offset differs per design, so the metric orders designs and the finalists' rating decides.
2. **Heat proxy point:** the required continuous shaft torque (`required_torques(req, rpm)[0]`) at each rating speed at or above the base speed, in the rated set (`frozenset(ROWS)`: iron factor high, torque factor 1 + `TORQUE_FLOOR`, mechanical loss at the high end). Speeds below the base speed carry the same torque at lower frequency, so they are dominated and skipped. `continuous_loss_w_per_kg` = the largest total loss over those speeds / mass.
3. **Copper in the proxy:** DC at the hot-spot limit temperature (`ctx.hot`, the resistance the rating uses) plus skin and proximity at that temperature (wire mode only; density mode has none and the `DENSITY_NOTE` says so). This is the upper end of the copper loss at that torque.
4. **No stroke at the proxy point:** the design is infeasible, with the note `"loss only: no stroke reaches the required continuous torque at N rpm"`. A cooling refusal (`MissingCoolingData`, `MissingLossData`) makes it infeasible as in the rated mode.
5. **Finalists:** per (ratio, cooling), seeds pooled, design lines deduplicated by id: feasible designs with finite `em_peak_kw_per_kg`, ordered by (−EM peak kW/kg, loss W/kg with NaN last, mass), first `BikeSpec.finalists` (default 5, 1 to 10). The loss is a tie-break and a column, never a cut: no measured link from W/kg to hot spot exists for these designs.
6. **Finalist rating:** `evaluate_design(CaseInputs(requirements_for(spec, ratio, cooling), Design.model_validate(line["design"]), winding="auto"), case_id=id, thermal=True, n_speeds=settings.n_speeds)`. This is the web "Evaluate" path on the exported file, so the file and the rated line agree. `evaluate_design` sets `rate_failed=True`, so a finalist that fails the rated check still gets rated numbers for the report. A failed status is written and not retried.
7. **Winner:** the existing rule (`recommendation`) over the rated finalist lines of the group. Before any finalist is rated the group has no winner and the report says `FINALISTS_PENDING`.
8. **Finalist phase timing:** after the last run key of each ratio, so the first ratio has a winner before the next ratio starts.
9. **`finalists` is not in the run hash.** Raising it on resume rates the extra designs. Lowering it keeps the lines already written.
10. **Export:** `OUT_DIR/setups/r{ratio:g}-{cooling}-{rank}-{id}.srm-setup.json` per rated finalist (rank 1 = best EM peak) and `r{ratio:g}-{cooling}-winner.srm-setup.json` for the winner, written atomically (`.tmp` then `os.replace`). Winding `"auto"` (as the web "candidate" case), limits unset, `search` section left out. `run` exports after each ratio, and `export SPEC OUT_DIR` rewrites them from the lines. In the rated mode the winner file is written from the design lines, and no finalist files.
11. **Mode switch:** `BikeSpec.loss_only: bool = False` sets `SearchSettings(thermal=False, loss_only=True)`. `SearchSettings` and `evaluate_stage2` refuse `loss_only` with `thermal=True` (ValueError). Both example specs set `loss_only: true`. The smoke spec sets `shortlist` 6 and `finalists` 2, so it measures both phases in about 4 h.

Accuracy against the 10 to 15 % target: the proxy is a loss, not a temperature. Its iron part carries the measured Kiyota factor (3.3 to 13.0) and `iron_uncertainty_rel` (fit + grade C 25 % + 2 %), so it is a ranking aid with about ±30 % on the iron share. The EM peak is about 10 to 12 % above the shaft rating. Only the rated finalists carry numbers that the target applies to.

## Review Focus

- A design whose EM peak is high but whose continuous point has no stroke: it is infeasible with the "loss only: no stroke" note and never becomes a finalist (Task 2).
- Kill during a finalist rating: no rated line, `run` returns False, and the resume rates the same finalist again with the same rank; a finalist that ended with an error status is not rated again (Task 4).
- Fewer feasible designs than `finalists` (or none): all of them are rated; with none, the report shows "none" and no setup file is written (Tasks 4, 5, 6).
- A design whose `mesh` holds more than the preset: `setup_document` raises ValueError naming the mesh, as the web export refuses it with 422 (Task 6).
- Lines from a srmapp 0.14.0 output (no `em_peak_kw_per_kg`, `continuous_loss_w_per_kg`, `loss_only`): `report` still reads them, missing values read as NaN or False (Task 5).

---

### Task 1: Loss proxy on the thermal context

**Files:**
- Modify: `src/srmapp/thermal.py` (`ThermalContext.load_at`, new `covering_stroke`, `loss_at`, `LossPoint`, `loss_proxy`)
- Test: `tests/app/test_thermal_drag.py`

**Interfaces:**
- Produces:
  - `@dataclass(frozen=True) class LossPoint: rpm: float; torque_nm: float; copper_w: float; iron_w: float; mechanical_w: float` with property `total_w` (sum of the three).
  - `ThermalContext.covering_stroke(rpm: float, rows: frozenset, torque: float) -> tuple[StrokeTrace, StrokeLoss] | None`: the secant loop now inside `load_at` (same asks, same `RuntimeError` after `DRAG_MAX_STROKES`); `torque > 0` only.
  - `ThermalContext.loss_at(rpm, rows, torque) -> LossPoint | None`: copper = `q * heat.i_rms**2 * self.hot.resistance + heat.skin_ref_w + heat.prox_ref_w` from `point_heat(...)` called exactly as `load_at` calls it; iron = `sl.iron_w * iron_factor(coeffs, trace)`; mechanical = `mech.total_w`.
  - `loss_proxy(ctx: ThermalContext, n_speeds: int = 6, rows: frozenset = frozenset(ROWS)) -> dict[float, LossPoint | None]`: keys are `rating_speeds(req, n_speeds)` at or above `req.base_speed_rpm`; `{}` when `req.continuous_power_w` is None.

- [ ] **Step 1: Write the failing tests** (reuse `make(monkeypatch)`; give the ctx `q = 4`, `hot = SimpleNamespace(resistance=0.1)` and a `point_heat` stub returning `SimpleNamespace(i_rms=10.0, skin_ref_w=2.0, prox_ref_w=3.0)`):
  - `test_load_at_unchanged_after_covering_stroke`: the asks of `test_stroke_covers_torque_plus_loss_torque` are unchanged (keep that test; it must still pass).
  - `test_loss_at_sums_copper_iron_and_mechanical`: `p = ctx.loss_at(RPM, frozenset(ROWS), 2.0)`; `p.copper_w == pytest.approx(4 * 10.0**2 * 0.1 + 5.0)`, `p.iron_w == pytest.approx(IRON_W * IRON_FACTOR)`, `p.mechanical_w == MECH[True]`, `p.total_w == pytest.approx(p.copper_w + p.iron_w + p.mechanical_w)`.
  - `test_loss_at_continuous_stroke_takes_the_continuous_factor`: with `psi_on=1.0`, `p.iron_w == pytest.approx(IRON_W * IRON_CC)`.
  - `test_loss_proxy_speeds_from_base_up`: req base 3000, max 6000, `continuous_power_w=500.0`, `n_speeds=6`; keys equal `[3000.0, 4000.0, 5000.0, 6000.0]`, and each point's `torque_nm == pytest.approx(500.0 / (rpm * 2 * math.pi / 60))`.
  - `test_loss_proxy_without_continuous_power_is_empty`: `loss_proxy(ctx) == {}` and no stroke was asked.
  - `test_loss_proxy_no_stroke_gives_none`: `ctx.stroke` returning None gives `None` at every speed.
- [ ] **Step 2: Run** `pytest tests/app/test_thermal_drag.py -q`; expected: the new tests FAIL (`AttributeError: loss_at`), the old ones pass.
- [ ] **Step 3: Implement** in `src/srmapp/thermal.py`: move the loop out of `load.<locals>` into `covering_stroke`; `load_at`'s inner `load(torque)` calls it and keeps its zero-torque branch.
- [ ] **Step 4: Run** `pytest tests/app/test_thermal_drag.py tests/app/test_thermal_check.py -q`; expected: PASS.
- [ ] **Step 5: Commit** `git add src/srmapp/thermal.py tests/app/test_thermal_drag.py && git commit -m "thermal: covering_stroke, loss_at and loss_proxy"`.

### Task 2: `evaluate_stage2(loss_only=True)`

**Files:**
- Modify: `src/srmapp/evaluate.py` (`Evaluation` fields, `evaluate_stage2`)
- Create: `tests/app/test_app_loss_only.py`

**Interfaces:**
- Consumes: `th.thermal_context`, `th.loss_proxy`, `LossPoint` (Task 1).
- Produces:
  - `Evaluation.em_peak_kw_per_kg: float = NaN` (set on every `"ok"` evaluation, all modes), `continuous_loss_w_per_kg: float = NaN`, `loss_points: tuple[LossPoint, ...] = ()`.
  - `evaluate_stage2(..., loss_only: bool = False)`; `loss_only and thermal` raises `ValueError("loss_only needs thermal=False")`.
  - `LOSS_ONLY = "loss only"` note prefix in `srmapp.evaluate`.

- [ ] **Step 1: Write the failing tests** in `tests/app/test_app_loss_only.py`, built like `_ranked_eval` in `tests/app/test_app_evaluate.py` (mock `srmapp.evaluate.build_map`, `srmapp.evaluate.choose_turns`, `th.thermal_context`, `th.loss_proxy`):
  - `test_em_peak_is_lowest_power_from_base_over_mass`: envelope powers `[9e3, 6e3, 5e3]` at speeds `[1000, 3000, 6000]`, base 3000; `e.em_peak_kw_per_kg == pytest.approx(5.0 / e.mass_kg)` with `thermal=False` (no loss-only, no proxy call).
  - `test_loss_only_takes_the_worst_speed`: proxy `{3000: LossPoint(3000, 2, 100, 50, 10), 6000: LossPoint(6000, 1, 40, 200, 30)}`; `e.continuous_loss_w_per_kg == pytest.approx(270 / e.mass_kg)`, `len(e.loss_points) == 2`, `e.feasible`, `e.rating is None`, `"not thermally rated" in e.error`, and `check_requirement` and `rate_context` were never called.
  - `test_loss_only_no_stroke_is_infeasible`: proxy with `6000: None`; `not e.feasible`, `"loss only: no stroke reaches the required continuous torque at 6000 rpm" in e.error`, `math.isnan(e.continuous_loss_w_per_kg)`.
  - `test_loss_only_cooling_refusal_is_infeasible`: `thermal_context` raises `MissingCoolingData("end spray")`; `not e.feasible`, `"end spray" in e.error`.
  - `test_loss_only_skips_proxy_without_em_feasible_winding`: `choice.feasible` False; `loss_proxy` not called, `not e.feasible`.
  - `test_loss_only_with_thermal_raises`: `pytest.raises(ValueError, match="loss_only needs thermal=False")`.
  - `test_loss_only_cancel_is_cancelled`: `loss_proxy` raises `InterruptedError`; `e.status == "cancelled"`.
  - `test_loss_only_proxy_error_is_a_failed_evaluation`: `loss_proxy` raises `RuntimeError("boom")`; `e.status == "RuntimeError"`, `e.error == "boom"`.
- [ ] **Step 2: Run** `pytest tests/app/test_app_loss_only.py -q`; expected: FAIL (unknown keyword `loss_only`).
- [ ] **Step 3: Implement** a branch `if not thermal and loss_only:` beside the `not thermal` branch: when `choice.feasible`, `ctx = th.thermal_context(req, design, result, point.winding, solver=..., workers=..., cache_dir=..., cancel=...)`, then `th.loss_proxy(ctx, n_speeds)`; refusals, `InterruptedError` and other exceptions follow the rated branch's handling. Keep the note `"power check without iron, windage and friction loss (thermal off)"` and add `f"{LOSS_ONLY}: continuous loss {w:.0f} W/kg at {rpm:.0f} rpm (copper at the hot-spot limit, iron x the rated factor)"`. `feasible` also needs every proxy point to be non-None.
- [ ] **Step 4: Run** `pytest tests/app/test_app_loss_only.py tests/app/test_app_evaluate.py -q`; expected: PASS.
- [ ] **Step 5: Commit** `git add src/srmapp/evaluate.py tests/app/test_app_loss_only.py && git commit -m "evaluate: loss-only mode with the continuous-loss proxy and EM peak kW/kg"`.

### Task 3: Search setting and finalist rule

**Files:**
- Modify: `src/srmapp/pipeline.py`
- Test: `tests/app/test_app_pipeline.py`

**Interfaces:**
- Produces:
  - `SearchSettings.loss_only: bool = False`; `__post_init__` raises `ValueError("loss_only needs thermal=False")` when both are true; `run_search` passes `loss_only=settings.loss_only` to `evaluate_stage2`.
  - `class Shortlistable(Protocol)`: `feasible: bool`, `mass_kg: float`, `em_peak_kw_per_kg: float`, `continuous_loss_w_per_kg: float`.
  - `finalists(evals: Sequence[S], k: int) -> tuple[S, ...]` (rule of Decision 5).

- [ ] **Step 1: Write the failing tests:**
  - `test_loss_only_reaches_evaluate_stage2`: `SearchSettings(thermal=False, loss_only=True, shortlist=2, n_candidates=12, seed=1)` with `_fake`; every call has `kw["loss_only"] is True and kw["thermal"] is False`.
  - `test_loss_only_with_thermal_is_refused`: `pytest.raises(ValueError)` on `SearchSettings(loss_only=True)`.
  - `test_finalists_order_and_cut`: `SimpleNamespace` items (peak, loss, mass, feasible): `(5, 10, 3, T)`, `(6, 20, 4, T)`, `(6, 10, 5, T)`, `(9, 1, 1, F)`, `(nan, 1, 1, T)`, `(6, nan, 2, T)`; `finalists(items, 3)` gives the items `(6, 10, 5)`, `(6, 20, 4)`, `(6, nan, 2)` in that order; `finalists(items, 10)` has 4 items.
- [ ] **Step 2: Run** `pytest tests/app/test_app_pipeline.py -q`; expected: the three FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `pytest tests/app/test_app_pipeline.py tests/app/test_app_shortlist.py -q`; expected: PASS.
- [ ] **Step 5: Commit** `git add src/srmapp/pipeline.py tests/app/test_app_pipeline.py && git commit -m "pipeline: loss_only setting and finalist rule"`.

### Task 4: Bike search finalist phase

**Files:**
- Modify: `src/srmapp/bike_search.py` (`BikeSpec`, `settings_for`, `design_line`, `DesignLine`, `run_all`, new `rate_finalists`)
- Test: `tests/app/test_app_bike_search.py`

**Interfaces:**
- Consumes: `finalists` (Task 3), `Evaluation.em_peak_kw_per_kg`, `continuous_loss_w_per_kg`, `loss_points` (Task 2), `srmapp.case.CaseInputs`, `evaluate_design`.
- Produces:
  - `BikeSpec.loss_only: bool = False`, `BikeSpec.finalists: int = Field(5, ge=1, le=10)`.
  - `settings_for(spec, seed)` adds `thermal=False, loss_only=True` when `spec.loss_only`.
  - `design_line(ev, key, rhash, seconds, *, kind: str = "design", loss_only: bool = False, rank: int | None = None) -> dict` adds `kind`, `loss_only`, `rank`, `em_peak_kw_per_kg`, `continuous_loss_w_per_kg`, `loss_points` (list of `LossPoint` dicts, values through `_num`).
  - `DesignLine` gains `em_peak_kw_per_kg: float`, `continuous_loss_w_per_kg: float` (from `d.get(...)`, None or missing reads NaN).
  - `finalist_inputs(spec: BikeSpec, line: dict) -> CaseInputs`.
  - `rate_finalists(spec, out_dir, ratio, *, cache_dir, workers, stop) -> bool`: per cooling in spec order, ranks `finalists(...)` over the design lines of (ratio, cooling) and writes a `kind="rated"` line (origin seed and `run_hash`, `rank` 1-based) for each finalist without one. False when `stop` ended it.

- [ ] **Step 1: Write the failing tests** (`Fake` sets `em_peak_kw_per_kg=5.5 / stage.mass.total`; patch `srmapp.bike_search.evaluate_design` with a fake that records `(case_id, inputs.requirements.cooling, inputs.winding)` and returns a rated `Evaluation`):
  - `test_loss_only_spec_sets_the_settings`: `settings_for(_bspec(loss_only=True), 1)` has `thermal is False and loss_only is True`; `settings_for(_bspec(), 1).loss_only is False`.
  - `test_finalists_rated_after_the_ratio`: `_bspec(loss_only=True, finalists=2, coolings={"jacket": CoolingSetup()})`, shortlist 3; `run_all` is True, exactly 2 `kind == "rated"` lines with ranks `[1, 2]`, their ids are the 2 design ids with the highest `em_peak_kw_per_kg`, every recorded `winding == "auto"`, and the rated lines come after the `kind == "run"` line.
  - `test_finalists_resume_rates_only_the_missing`: a stop that turns true during the second `evaluate_design` call; the first `run_all` returns False with 1 rated line; a second `run_all` calls `evaluate_design` once, for the rank-2 id, and ends with 2 rated lines.
  - `test_failed_finalist_is_not_rated_again`: the fake returns status `"RuntimeError"`; the line is written; a second `run_all` makes no `evaluate_design` call.
  - `test_fewer_feasible_than_finalists`: all but one design infeasible; one rated line.
  - `test_rated_mode_has_no_finalist_phase`: `_bspec()` (loss_only False); `evaluate_design` not called.
  - `test_finalist_inputs_rebuild_the_case`: `finalist_inputs(spec, line)` has `requirements == requirements_for(spec, line["ratio"], line["cooling"])` and `design == Design.model_validate(line["design"])`.
- [ ] **Step 2: Run** `pytest tests/app/test_app_bike_search.py -q`; expected: the new tests FAIL.
- [ ] **Step 3: Implement.** In `run_all`, loop ratio by ratio over `run_keys(spec)`; after the last key of a ratio, `if spec.loss_only and not rate_finalists(...): return False`. `on_evaluation` passes `loss_only=spec.loss_only`. Rated lines are skipped by `run_all`'s existing per-key filter (they carry `kind="rated"`, never `"run"`).
- [ ] **Step 4: Run** `pytest tests/app/test_app_bike_search.py -q`; expected: PASS.
- [ ] **Step 5: Commit** `git add src/srmapp/bike_search.py tests/app/test_app_bike_search.py && git commit -m "bike search: loss-only mode and finalist rating per ratio"`.

### Task 5: Winner and report over the rated finalists

**Files:**
- Modify: `src/srmapp/bike_search.py` (`Winner`, `winners`, `_cells`, `ROWS`, `format_report`)
- Test: `tests/app/test_app_bike_search.py`

**Interfaces:**
- Produces:
  - `Winner` gains `finalists: tuple[DesignLine, ...]` (rated lines by rank) and `pending: bool` (loss-only design lines exist, no rated line).
  - `winners(lines)`: per (ratio, cooling), the rule runs over the `kind="rated"` lines (deduplicated by id) when the group's design lines have `loss_only`, else over the design lines as today.
  - `FINALISTS_PENDING = "loss-only search: the finalists are not rated yet, so no winner"`.
  - `ROWS` gains `"EM peak kW/kg"` and `"continuous loss W/kg"`; after the table, one line per finalist: `f"{ratio:g} / {cooling} #{rank}: {id} EM peak {x:.2f} kW/kg, loss {y:.0f} W/kg, rated {c:.2f} / {p:.2f} kW/kg, feasible={f}"` (`-` for a missing value).

- [ ] **Step 1: Write the failing tests:**
  - `test_winner_comes_from_rated_lines`: loss-only design lines A (lighter) and B, rated line for B only, feasible with finite rated values; `winners(lines)[key].winner.data["id"] == "B"`.
  - `test_pending_finalists_have_no_winner`: loss-only design lines, no rated lines; `winner is None`, `pending`, and `FINALISTS_PENDING in format_report(...)`.
  - `test_rated_mode_rule_unchanged`: the existing `test_winner_rule_equals_search_result` passes unchanged.
  - `test_report_lists_finalists`: two rated lines; the report has the lines `"... #1: ..."` and `"... #2: ..."` in rank order.
  - `test_old_lines_still_report`: a 0.14.0-style design line without the new keys; `format_report(winners(...))` runs and shows `-` for EM peak.
- [ ] **Step 2: Run** `pytest tests/app/test_app_bike_search.py -q`; expected: the new tests FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `pytest tests/app/test_app_bike_search.py -q`; expected: PASS.
- [ ] **Step 5: Commit** `git add src/srmapp/bike_search.py tests/app/test_app_bike_search.py && git commit -m "bike search: winner over rated finalists, finalist rows in the report"`.

### Task 6: Setup file export

**Files:**
- Modify: `src/srmapp/case.py` (new `setup_document`)
- Modify: `src/srmapp/bike_search.py` (new `export_setups`, `export` subcommand, call from `run_all`)
- Test: `tests/app/test_app_bike_search.py`, `tests/web/test_web_setup.py`

**Interfaces:**
- Produces:
  - `setup_document(inputs: CaseInputs) -> dict`: the JSON of a version-1 `srm-setup` file without the `search` section (keys `schema`, `version`, `requirements`, `geometry` with `machine` minus `materials` and `preset`, `materials`, `winding`, `drive`). Raises `ValueError("the design's mesh settings hold more than the preset: a setup file cannot carry them")` when `inputs.design.mesh != MeshSettings(preset=inputs.design.mesh.preset)`.
  - `export_setups(spec: BikeSpec, out_dir: Path) -> list[Path]` (Decision 10); `main` gains `export SPEC OUT_DIR`; `run_all` calls it after each ratio (after `rate_finalists` in loss-only mode).

- [ ] **Step 1: Write the failing tests:**
  - In `tests/web/test_web_setup.py`, `test_setup_document_equals_the_web_export(client)`: for the reference 8/6 case, `setup_document(CaseInputs.model_validate(case["inputs"])) == client.get(f"/api/cases/{id}/setup").json()`, and `case_inputs_from_setup(SetupFile.model_validate(doc)) == inputs`.
  - In `tests/web/test_web_setup.py`, `test_setup_document_refuses_extra_mesh_settings`: a design with `MeshSettings(preset="screening", scale=0.5)` raises ValueError matching `"mesh settings"`.
  - In `tests/app/test_app_bike_search.py`, `test_export_writes_finalists_and_winner`: after the Task 4 run (2 rated finalists, the fake makes rank 2 the recommended one), `export_setups` returns the paths `setups/r1-jacket-1-<id1>.srm-setup.json`, `setups/r1-jacket-2-<id2>.srm-setup.json`, `setups/r1-jacket-winner.srm-setup.json`; the winner file's bytes equal the rank-2 file's; each file loads with `json.loads` and has `schema == "srm-setup"` and `winding == {"mode": "auto", "fixed": None, ...}`; no `.tmp` file is left.
  - `test_export_without_winner_writes_no_winner_file`: no feasible design; `export_setups` returns `[]`.
  - `test_export_command_matches_run`: `main(["export", spec_file, str(out)])` after a run leaves the same file set and bytes.
- [ ] **Step 2: Run** `pytest tests/web/test_web_setup.py tests/app/test_app_bike_search.py -q`; expected: the new tests FAIL.
- [ ] **Step 3: Implement.** `setup_document` dumps with `model_dump(mode="json")`, the same field set `setup_from_case` fills; do not import `srmweb`.
- [ ] **Step 4: Run** `pytest tests/web/test_web_setup.py tests/app tests/test_import_rules.py -q -m "not slow"`; expected: PASS (this is the one full `tests/app` run of the plan).
- [ ] **Step 5: Commit** `git add src/srmapp/case.py src/srmapp/bike_search.py tests/app/test_app_bike_search.py tests/web/test_web_setup.py && git commit -m "bike search: write finalists and winner as setup files"`.

### Task 7: Version, specs and docs

**Files:**
- Modify: `src/srmapp/__init__.py` (`__version__ = "0.15.0"`), `examples/bike_search_smoke.json` (`"loss_only": true`, `"finalists": 2`, `shortlist` 6), `examples/bike_search.json` (`"loss_only": true`, `"finalists": 5`), `docs/bike-search.md` (modes, finalists, setup files, time), `CLAUDE.md` (bike search paragraph: srmapp 0.15.0, loss-only mode, finalists, `export`), `docs/bike-v1-gates-results.md` (new section "Loss-only search" with Decisions 1 to 5 and the accuracy paragraph).
- Test: `tests/app/test_app_bike_search.py::test_example_specs_load`

- [ ] **Step 1: Extend** `test_example_specs_load`: `smoke.loss_only and full.loss_only`, `smoke.finalists == 2`, `full.finalists == 5`.
- [ ] **Step 2: Run** it; expected: FAIL. Edit the specs and the version; run again; expected: PASS. Also run `pytest tests/web/test_web_misc_routes.py -q` (health reports versions).
- [ ] **Step 3: Write the docs.** `docs/bike-search.md`: one section "Loss-only mode" (what it ranks, the proxy, the finalists, the setup files and how to open one in the web app: Import setup file, then Evaluate).
- [ ] **Step 4: Commit** `git add src/srmapp/__init__.py examples/bike_search_smoke.json examples/bike_search.json docs/bike-search.md docs/bike-v1-gates-results.md CLAUDE.md tests/app/test_app_bike_search.py && git commit -m "srmapp 0.15.0: loss-only bike search docs and specs"`.

### Task 8: Smoke run recorded

**Files:**
- Modify: `docs/bike-v1-gates-results.md` (section "Loss-only search": smoke table), `docs/bike-search.md` (Time section)

- [ ] **Step 1: Run** the smoke spec on the LattePanda with the `systemd-run` line of `docs/bike-search.md` (unit `bike-smoke`, output `runs/bike-smoke-loss`, cache `cache-bike`). Expected: exit 0, then `report` shows one winner or names why none, and `runs/bike-smoke-loss/setups/` holds the finalist files.
- [ ] **Step 2: Check** one setup file in the web app: Import setup file creates a stale draft case with the same pole set, OD and stack. Record whether the finalist's map was a cache hit (`map_cache_hit(finalist_inputs(spec, line), cache_dir)` before the rating, printed by a two-line script with a main guard).
- [ ] **Step 3: Record** in a table: designs evaluated, seconds per loss-only design (median and range, from `seconds`), seconds per rated finalist, the old seconds per rated design (3298 s on the 8/6 screening case), each finalist's EM peak kW/kg, loss W/kg, rated continuous and peak kW/kg, and the winner. Name the ratio of EM peak to rated peak per finalist (the offset of Decision 1).
- [ ] **Step 4: Commit** `git add docs/bike-v1-gates-results.md docs/bike-search.md && git commit -m "docs: loss-only smoke search times and finalists"`.

### Task 9: Step report

**Files:**
- Create: `docs/reports/bike-v1-loss-only.md` from `docs/reports/TEMPLATE.md`
- Modify: `docs/reports/README.md` (one row: "Bike v1, loss-only search and winner export", merge date, PR, link)

- [ ] **Step 1: Write** the report after CI is green on the PR: Goal, What shipped, Results (the Task 8 table in short), Decisions (the 11 above, dated), Open after this step (proxy has no measured link to hot spot; mutual coupling; full search), Evidence (paths). Style: `docs/writing-plan.md`.
- [ ] **Step 2: Commit** `git add docs/reports/bike-v1-loss-only.md docs/reports/README.md && git commit -m "Step report: loss-only bike search and winner export"`.
