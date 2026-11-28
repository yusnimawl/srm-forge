# Rating Speed-up and Assumed Expansion Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Cut the shaft-torque rating time (8/6 screening: 5141 s) by warm-starting each stroke's field solves, with no change to any rated number, and let the air-gap closure check run on 10JNEX900 with a labelled assumed expansion coefficient.

**Architecture:** A rating solves about 87 strokes per 2 speeds (214 for 6), each stroke 60 nonlinear field solves started from A = 0 (14 Newton iterations, 3.2 s). `solve_point` already accepts `initial`; a solve started from the neighbouring stroke's converged A takes 4 iterations (0.83 s) and gives B equal to 1e-13 (measured 2026-11-29, `/tmp/prof/micro.py`). `ThermalContext` keeps the latest solved A per stroke and passes it to the next. Separately, one number changes in the material file and the gap limit carries a caveat.

**Tech Stack:** Python 3.12, NumPy, NGSolve through `srmcore.solvers`; pytest. No new dependency.

**Spec:** `docs/superpowers/specs/2026-11-05-r5-thermal-stress-design.md` (rating and gap closure); results `docs/bike-v1-gates-results.md`; profile that sets this plan: 2-speed rating of the 8/6 screening case, 2060 s, field solves 1760 s (85 %) in 87 calls, drive search 44 s, thermal solves 35 s, loss maths about 200 s, pool start-up 1.9 s per stroke (owner rule: correctness over speed, so no number may change beyond solver tolerance).

## Global Constraints

- Every rated number (continuous and peak torque, hot spots, strokes asked) stays equal to the record `docs/validation/bike_gates_rating_screening.json` within 1e-6 relative; the iron loss of a stroke within 1e-9 relative of a cold solve.
- Solver tolerance is unchanged: residual and ΔA below 1e-8 (`NewtonSettings`). A warm start that does not converge is re-solved cold; it never fails a stroke the cold solve would pass.
- Layering: `srmcore` never imports `srmapp`; `tests/test_import_rules.py` stays green. `srmcore.maps.stroke` and `maps.point` are in the engine digest (`tools/engine_digest.py`): after Task 1 run `python tools/engine_digest.py --update`. Ruling: `ENGINE_REVISION` is not bumped, because a warm start changes B by solver tolerance only (1e-13 measured) and `stroke_fields` is not used by the map.
- Versions: srmapp 0.12.1, srmweb 0.12.3 (`RATING_BUDGET_S` changes; regenerate `web/openapi.json` and `web/src/api/schema.ts`; `web/` package version stays 0.12.0), srmcore stays 0.8.0.
- Scripts that build maps or run strokes need `if __name__ == "__main__":` (spawn pool).
- Worktree: `/home/server/srm-forge-speed`, branch `rating-speedup`; run tests with `PYTHONPATH=src` and `/home/server/srm-forge/.venv/bin/python`.
- Code comments describe the code as it is, no task history.

## Review Focus

- A warm start that fails to converge (a large current step between strokes): the angle is re-solved cold and the stroke still returns; test with a forced failure.
- `start` of the wrong shape (different mesh or angle count): `ValueError`, not a silent cold solve.
- A stroke served from the disk cache has no solved A: the next stroke solves cold, and nothing breaks.
- Memory: `ThermalContext` holds one A array, not one per stroke; stored strokes carry `fields.a = None`.
- A cancel during a warm solve raises `InterruptedError` as before.
- The first stroke of a new speed starts from the latest stroke of any speed, not from zero, and its numbers equal a cold solve.
- Gap closure with the assumed expansion: the thermal part can now fail a design; the note and caveat say "assumed".

---

### Task 1: Warm start in `stroke_fields`

**Files:**
- Modify: `src/srmcore/maps/stroke.py` (`_solve_job`, `_raw_fields`, `stroke_fields`, `StrokeFields`)
- Test: `tests/maps/test_stroke.py`
- Modify: `tests/maps/engine_digest_pin.json` (by `python tools/engine_digest.py --update`)

**Interfaces:**
- Produces: `stroke_fields(static, design, angles, currents, *, solver="ngsolve", workers=None, cache_dir=None, progress=None, cancel=None, start: np.ndarray | None = None) -> StrokeFields`. `start` has shape `(len(angles), n_nodes)`, one node vector A per angle (the `a` of an earlier stroke on the same static mesh and the same angles). `StrokeFields` gains `a: np.ndarray | None = None`, the solved node vectors `(n_t, n_nodes)`; `None` when the fields came from the cache.
- Consumes: `solve_point(..., initial=...)`, `FieldSolution.a`.

- [ ] **Step 1: Write the failing tests** in `tests/maps/test_stroke.py` (names and assertions):
  - `test_warm_start_equals_cold`: solve a stroke cold (`workers=1`, no `start`); solve a second stroke at currents × 1.03 cold and with `start=first.a`; `np.testing.assert_allclose` on `stator.b`, `rotor.b`, `b_coil` with `rtol=1e-9, atol=1e-12`; `second_warm.a.shape == (n_angles, n_nodes)`.
  - `test_warm_start_uses_fewer_iterations`: patch `srmcore.maps.stroke.solve_point` with a wrapper that records `r.iterations`; the sum over the warm stroke is below half the sum over the cold stroke.
  - `test_warm_start_falls_back_cold`: patch `solve_point` so a call with `initial` not None returns a `PointResult` with status `NONCONVERGED` once; the stroke still equals the cold one and the cold re-solve happened for that angle only.
  - `test_start_shape_checked`: `start` of shape `(n_angles - 1, n_nodes)` raises `ValueError` naming "start".
  - `test_cached_stroke_has_no_solution`: the second call with the same `cache_dir` returns `fields.a is None`.
- [ ] **Step 2: Run** `PYTHONPATH=src pytest tests/maps/test_stroke.py -k "warm or start or cached_stroke" -v`; expected: FAIL (`start` unknown).
- [ ] **Step 3: Implement.** `_solve_job` takes `(angle, currents, a0)`, solves with `initial=a0`, retries once with `initial=None` when the status is `NONCONVERGED` and `a0` was given, returns `(status, b, a)`; `_raw_fields` builds the jobs from `start` rows (or `None`), returns `b` and `a` stacks; `stroke_fields` validates `start` shape, stores `a` in `StrokeFields` (not in the cache file, not in the cache key). Keep the in-process path (`workers <= 1`) identical.
- [ ] **Step 4: Run** `PYTHONPATH=src pytest tests/maps tests/test_import_rules.py -q -m "not slow"`; expected: PASS, apart from the engine-digest test.
- [ ] **Step 5: Update the pin** with `python tools/engine_digest.py --update`; run `tests/maps/test_engine_revision.py`; expected: PASS. Ledger line: `Ruling: ENGINE_REVISION not bumped — warm start changes B by 1e-13, stroke_fields is not on the map path — a stale stroke cache would read the same numbers`.
- [ ] **Step 6: Commit** `git add src/srmcore/maps/stroke.py tests/maps/test_stroke.py tests/maps/engine_digest_pin.json && git commit -m "Warm-start stroke field solves from an earlier stroke's node vectors"`.

---

### Task 2: `ThermalContext` passes the latest solution on

**Files:**
- Modify: `src/srmapp/losses.py` (`stroke_losses` gets `start`)
- Modify: `src/srmapp/thermal.py` (`ThermalContext.__init__`, `ThermalContext.stroke`)
- Test: `tests/app/test_thermal_drag.py` (fast), `tests/app/test_thermal_check.py` or the slow rating test that holds the 8/6 screening rating (equality)

**Interfaces:**
- Consumes: Task 1's `stroke_fields(..., start=...)` and `StrokeFields.a`.
- Produces: `stroke_losses(..., start: np.ndarray | None = None)`, passed to `stroke_fields`; `ThermalContext.warm: tuple[float, np.ndarray] | None` (rpm, A) of the latest solved stroke. `ThermalContext.stroke` passes `start=` the held A (the latest stroke at the same rpm, else the latest overall; both are the one held array), stores the new `sl.fields.a` in `warm`, and stores the stroke in `self.strokes` with `fields.a = None` (`dataclasses.replace`), so the context holds one A array in total.

- [ ] **Step 1: Write the failing tests** in `tests/app/test_thermal_drag.py`: with `srmapp.thermal.stroke_losses` replaced by a stub that records its `start` argument and returns a `StrokeLoss`-shaped object whose `fields.a` is a marker array:
  - `test_second_stroke_gets_the_first_solution`: first `ctx.stroke(rpm, t1)` gets `start is None`; second gets the marker of the first.
  - `test_stored_strokes_drop_the_solution`: every `ctx.strokes[k][1].fields.a is None`.
  - `test_cached_stroke_keeps_the_warm_start`: when a stroke returns `fields.a = None` (cache hit), `ctx.warm` keeps the earlier array.
  - `test_cancel_still_interrupts`: a `cancel` that returns true raises `InterruptedError` before any solve.
- [ ] **Step 2: Run** `PYTHONPATH=src pytest tests/app/test_thermal_drag.py -v`; expected: FAIL.
- [ ] **Step 3: Implement** `stroke_losses(start=...)` pass-through and the `ThermalContext` changes above.
- [ ] **Step 4: Run** `PYTHONPATH=src pytest tests/app -q -m "not slow"`; expected: PASS.
- [ ] **Step 5: Equality run (slow, about 35 min, background with `systemd-run --user --scope`).** Run `PYTHONPATH=src python examples/rating_timing.py --preset screening --json /tmp/speedup_screening.json` and compare with `docs/validation/bike_gates_rating_screening.json`: for every speed set, `continuous_nm`, `peak_nm` and `iron_w` of each stroke within 1e-6 relative, `n_strokes` equal (214). Write the comparison as `examples/rating_compare.py A.json B.json` (prints the largest relative difference per quantity, exit 1 above 1e-6) with a short unit test on two small synthetic records.
- [ ] **Step 6: Commit** `git add src/srmapp/losses.py src/srmapp/thermal.py tests/app examples/rating_compare.py && git commit -m "Rating: warm-start each stroke from the previous stroke's solution"`.

---

### Task 3: Assumed expansion coefficient for 10JNEX900

**Files:**
- Modify: `src/srmcore/materials/data/10JNEX900.json` (`thermal.expansion`, provenance source)
- Modify: `src/srmapp/limits.py` (`gap_limit`)
- Modify: `docs/r5-sources.md` (table row 1d', the "Not found" paragraph)
- Test: `tests/app/test_limits.py`, `tests/materials/` (the test that loads the library thermal blocks)

**Interfaces:**
- Produces: `thermal.expansion == 1.2e-05` (1/K) in the material file; the `thermal.provenance.source` string gains: "Expansion 12e-6 1/K: an assumption (owner, 2026-11-29: use assumptions until the jystator data arrive), the usual range for silicon steel; no source read for 10JNEX900 or Fe-6.5Si; replace with the JFE or lot value". `gap_limit` adds a `caveat` to the returned `Limit` (and thus to the evaluation notes) whenever the closure is computed and the stator or rotor material's `thermal.confidence` is `"C"`: `"expansion coefficient is an assumption (grade C), not measured"`.
- Consumes: `Limit(name, status, value, limit, note, caveat)`; `load_material(name).thermal`.

- [ ] **Step 1: Write the failing tests:**
  - `test_gap_limit_runs_with_assumed_expansion`: a rating of the 8/6 test case (or a stub `Rating.gap` with finite `closure` values) with 10JNEX900 gives `status in {"pass","fail"}`, not `not_run`, and `limit.caveat` contains "assumption".
  - `test_gap_limit_not_run_without_expansion`: a material with `expansion=None` still gives `not_run` (keep the existing test, point it at a material without expansion, for example `M19` or a synthetic one).
  - `test_expansion_value_and_source_label`: `load_material("10JNEX900").thermal.expansion == 1.2e-5` and its source string contains "assumption".
- [ ] **Step 2: Run** the three tests; expected: FAIL.
- [ ] **Step 3: Implement** the JSON edit, the `gap_limit` caveat (compute it from the two materials' `thermal.confidence`), and the docs edits (row 1d' reads "assumed 12e-6 1/K, owner 2026-11-29, no source"; the "Not found" paragraph says the expansion is an assumption, the other fields stay `None`).
- [ ] **Step 4: Run** `PYTHONPATH=src pytest tests/app tests/materials tests/maps/test_identity.py tests/post -q -m "not slow"`; expected: PASS. Fix any test that expected `not_run` for 10JNEX900 by changing it to the new behaviour, not by weakening an assertion. The map hash must not change (`tests/maps/test_identity.py`: the thermal block is outside `material_digest`).
- [ ] **Step 5: Commit** `git add -A src tests docs/r5-sources.md && git commit -m "10JNEX900: assumed thermal expansion 12e-6 1/K, gap check carries the caveat"`.

---

### Task 4: Measure, record, budgets, versions, docs

**Files:**
- Create: `docs/validation/rating_speedup_screening.json` (from `examples/rating_timing.py`), `docs/validation/rating_speedup_profile.json` (the profile, `examples/rating_profile.py`)
- Create: `examples/rating_profile.py` (the profile script of `/tmp/prof/profile_rating.py`, cleaned up: spawn guard, `--n-speeds`, `--json`)
- Modify: `src/srmweb/cases.py` (`RATING_BUDGET_S`), `src/srmapp/__init__.py` (0.12.1), `src/srmweb/__init__.py` (0.12.3), `web/openapi.json`, `web/src/api/schema.ts`, `pyproject.toml` if it carries versions, `docs/bike-v1-gates-results.md`, `docs/r5-thermal-results.md`, `CLAUDE.md`
- Test: `tests/web/test_web_cases.py` (or the test that pins `RATING_BUDGET_S`)

**Interfaces:**
- Consumes: Task 2's timing record; the old record `docs/validation/bike_gates_rating_screening.json` (5141 s).
- Produces: `RATING_BUDGET_S["screening"] = measured_s × 1.25`; `full` and `reference` = their present values × (new screening measured / 5141), still labelled "scaled, not measured".

- [ ] **Step 1: Run the timing** on the branch (background, `systemd-run --user --scope`): `PYTHONPATH=src python examples/rating_timing.py --preset screening --json docs/validation/rating_speedup_screening.json`; then the comparison `python examples/rating_compare.py docs/validation/bike_gates_rating_screening.json docs/validation/rating_speedup_screening.json` (exit 0). If the rating is not faster than 5141 s, stop and report; do not edit budgets.
- [ ] **Step 2: Write the failing test**: the budget test asserts `RATING_BUDGET_S` equals the new formula (screening = measured × 1.25 rounded to the digits in the comment).
- [ ] **Step 3: Implement** the budgets, the comment above `RATING_BUDGET_S` (what was measured, the date, what is scaled), the version bumps, regenerate `web/openapi.json` and `schema.ts` (`python -m srmweb.openapi web/openapi.json; cd web; npm run gen:api`), and update the docs: `docs/bike-v1-gates-results.md` and `docs/r5-thermal-results.md` get the before and after (5141 s against the new time, strokes 214 equal, largest relative difference), the profile table, and the warm-start method in two sentences; `CLAUDE.md` replaces "the rating takes about 7x longer (5141 s against 739 s); ... a speed-up is an open Tracker item" with the new measured time, and the budget sentence. Keep the 4 h 11 min slow-CI line out of CLAUDE.md; the tracker row carries it.
- [ ] **Step 4: Run** `PYTHONPATH=src pytest -m "not slow" -q` (the fast suite) and `cd web && npx vitest run`; expected: PASS.
- [ ] **Step 5: Commit** `git add -A && git commit -m "Rating speed-up record, budgets, versions srmapp 0.12.1 and srmweb 0.12.3"`.
