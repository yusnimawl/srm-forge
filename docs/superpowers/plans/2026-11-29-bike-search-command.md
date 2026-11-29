# Bike Search Command Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A command `python -m srmapp.bike_search run SPEC.json OUT_DIR` that runs the bike search for each (total ratio, seed, cooling) of a spec file, appends one JSON line per finished design, survives a kill and resumes, and `report OUT_DIR` that prints each ratio's winner side by side (Bike motor v1 part 4).

**Architecture:** `run_search` gets two additive keywords: `on_evaluation(evaluation, seconds)`, called after each new evaluation, and `done: Mapping[str, PriorEvaluation]`, designs already finished, which are skipped but still counted (shortlist budget, per-pole-set feasible cap, same-failure stop), so a resumed run picks the same designs. The winner rule moves out of `SearchResult` into module functions over a small protocol, so the report applies the same rule to records read back from the lines. The new module `srmapp/bike_search.py` holds the spec model, the line format, the output-directory I/O (lock, torn-tail repair, run hash) and the two commands.

**Tech Stack:** Python 3.12, pydantic, standard library (`argparse`, `fcntl`, `signal`, `json`, `hashlib`); pytest with `evaluate_stage2` mocked. No new dependency.

**Spec:** `docs/superpowers/specs/2026-10-12-roadmap-r1-r10-design.md` (Bike motor v1 parts 4 to 6); the requirement numbers come from `bike(ratio)` in `examples/bound_share.py`; the winner rule is `SearchResult.recommended` / `margin_sensitive` / `recommendation` / `notes` in `src/srmapp/pipeline.py`.

## Global Constraints

- Bike requirements per ratio, from `examples/bound_share.py`: wheel 1326 r/min, top = wheel x ratio, base = top / 3, peak 30 kW at the shaft, peak torque = P / omega_base, bus 300 V, max bus 420 V, OD 0.200 m, length 0.18 m, 170 A, 20 kHz, continuous 12 kW. The spec file carries these; the code hard-codes none of them.
- The ratio changes the sampled designs (the generator puts `max_speed_rpm` into `RadialSRMParams`, so the design JSON, the candidate id and the map hash differ). The cooling changes only the rating: stage 1, the hard limits and the sampling read no cooling, so the designs of one (ratio, seed) are the same for both coolings and their maps come from the map cache. Do not claim sharing across ratios in code comments or docs.
- Correctness over speed: no setting is lowered to save time; a resumed run must evaluate exactly the designs an uninterrupted run would.
- A line is written only for a design whose evaluation finished (`status != "cancelled"`) while no stop signal was received; one `write` of the line plus `"\n"`, then `flush` and `os.fsync`.
- JSON lines hold no NaN: non-finite floats are written as `null` (`json.dumps(..., allow_nan=False)` must pass).
- Layering: `srmapp` never imports `srmweb` (`tests/app/test_app_layering.py`).
- `srmapp/bike_search.py` ends with `if __name__ == "__main__": main()` (spawn pool).
- Versions: srmapp 0.12.1 to 0.13.0 (new public command); srmcore 0.8.0 and srmweb 0.12.3 unchanged (no web or engine change).
- Worktree run: `PYTHONPATH=src /home/server/srm-forge/.venv/bin/python -m pytest ...`.
- Code comments describe the code as it is, no task history. Docs follow `docs/writing-plan.md`; owner text uses plain names and is short.

## Review Focus

- A kill in the middle of a line write leaves a torn last line: the next `run` truncates the file to its last `"\n"` before appending, and `report` ignores a torn last line; a bad line that is not the last is an error naming its line number (Task 2).
- Resume writes no duplicate: a design id already in the lines for that run key is never evaluated or written again, and a run with a summary line is skipped whole (Task 3).
- The spec changed between runs on one directory: lines whose run key matches but whose `run_hash` differs make `run` exit with an error naming the run key; the hash covers the requirements, the search settings and the srmapp and srmcore versions (Task 3).
- Two processes on one directory: the second `run` exits at once with "another bike search holds OUT_DIR/lock" (`fcntl.flock`, non-blocking) (Task 3).
- SIGTERM from `systemctl --user stop`: the stop flag makes `cancel()` true, the design in flight writes no line (also when it ends with a worker-crash status because pool workers died), no run summary is written, and the process exits with 128 + signal number; the cache dir under `/tmp` is refused (tmpfs, lost at reboot) (Task 3).

---

### Task 1: `run_search` callback and resume, winner rule as functions

**Files:**
- Modify: `src/srmapp/pipeline.py` (`SearchResult`, `run_search`, new `PriorEvaluation`, `Rankable`, rule functions)
- Modify: `src/srmapp/evaluate.py` (`Evaluation` gains two properties)
- Test: `tests/app/test_app_pipeline.py`

**Interfaces:**
- Produces, in `srmapp.pipeline`:
  - `@dataclass(frozen=True) class PriorEvaluation: status: str; feasible: bool; error: str = ""`
  - `class Rankable(Protocol)`: attributes `feasible: bool`, `mass_kg: float`, `rated_continuous_kw_per_kg: float`, `rated_peak_kw_per_kg: float`, `nominal_holds: bool`, `hard_limit_failed: bool`.
  - `recommended(evals: Sequence[R]) -> tuple[R, ...]`, `margin_sensitive(evals) -> tuple[R, ...]`, `recommendation(evals) -> R | None`, `search_notes(evals) -> tuple[str, ...]`, each with the exact rule the `SearchResult` member of the same name has today (`R` bound to `Rankable`); the `SearchResult` members call them with `self.evaluations`.
  - `run_search(..., on_evaluation: Callable[[Evaluation, float], None] | None = None, done: Mapping[str, PriorEvaluation] | None = None)`.
- Produces, in `srmapp.evaluate.Evaluation`: properties `nominal_holds` (`nominal_check is not None and nominal_check.holds`) and `hard_limit_failed` (`any(lim.status == "fail" for lim in limits)`).

- [ ] **Step 1: Write the failing tests** in `tests/app/test_app_pipeline.py` (use `_fake` and `_req(peak_torque_nm=2.0, peak_power_w=630.0)` as the existing tests do):
  - `test_on_evaluation_gets_each_new_evaluation`: shortlist 3, seed 1; the callback receives 3 `(Evaluation, seconds)` pairs, ids equal `[e.id for e in res.evaluations]`, every `seconds >= 0`.
  - `test_done_designs_are_skipped_and_counted`: full run ids `full`; second run with `done={full[0]: PriorEvaluation("ok", True)}` calls `evaluate_stage2` for `full[1:]` only, in order, and `res.evaluations` ids equal `full[1:]`.
  - `test_done_failures_count_toward_the_stop`: a fake returning status `"RuntimeError"` (feasible False); with `done` holding the first two ids of an uninterrupted run as `PriorEvaluation("RuntimeError", False, "boom")`, exactly one new evaluation runs and `res.stopped` starts with `f"stopped after {MAX_SAME_FAILURES}"`.
  - `test_done_feasible_counts_toward_per_pole_set_cap`: `per_pole_set=1`, shortlist 6; the run with the first evaluated id of a pole set in `done` as feasible evaluates no other design of that pole set, and the evaluated ids equal the uninterrupted run's ids minus that one.
  - `test_rule_functions_equal_search_result`: on the evaluation sets the existing recommendation and margin-sensitive tests build, `recommendation(evals) is res.recommendation`, `margin_sensitive(evals) == res.margin_sensitive()`, `search_notes(evals) == res.notes`.
- [ ] **Step 2: Run** `PYTHONPATH=src .venv/bin/python -m pytest tests/app/test_app_pipeline.py -q`; expected: the five new tests FAIL (unknown keyword / import error), the old ones pass.
- [ ] **Step 3: Implement.** In the shortlist loop, after `pop(0)` and `done += 1`: if the id is in `done`, take status, feasible and error from the `PriorEvaluation` and run the same feasible-cap and failure-count code as for a new evaluation (no `progress`, no callback, not appended); otherwise time `evaluate_stage2` with `time.monotonic()` and call `on_evaluation(evaluation, seconds)` after the cancelled check and before the failure count. The rule functions read only the `Rankable` attributes.
- [ ] **Step 4: Run** `PYTHONPATH=src .venv/bin/python -m pytest tests/app/test_app_pipeline.py tests/app/test_app_shortlist.py tests/app/test_app_layering.py -q`; expected: PASS.
- [ ] **Step 5: Commit** `git add src/srmapp/pipeline.py src/srmapp/evaluate.py tests/app/test_app_pipeline.py && git commit -m "run_search: on_evaluation callback, resume of finished designs, winner rule as functions"`.

---

### Task 2: Spec file, line format and output-directory I/O

**Files:**
- Create: `src/srmapp/bike_search.py`
- Test: `tests/app/test_app_bike_search.py`

**Interfaces:**
- Consumes: `PriorEvaluation`, `Rankable` (Task 1); `Requirements`, `CoolingSetup`, `SearchSettings`.
- Produces, in `srmapp.bike_search`:
  - `class BikeSpec(BaseModel)` (frozen, `extra="forbid"`): `wheel_rpm: float > 0`, `base_share: float` in (0, 1], `requirements: dict` (every `Requirements` field except `peak_torque_nm`, `base_speed_rpm`, `max_speed_rpm`, `cooling`; a key among those four is a validation error), `ratios: tuple[float, ...]` (non-empty, each > 0), `coolings: dict[str, CoolingSetup]` (non-empty; names are `[a-z0-9_]+`), `seeds: tuple[int, ...]` (non-empty), `settings: dict` (keys limited to `n_candidates`, `shortlist`, `preset`, `per_pole_set`, `n_speeds`; others a validation error).
  - `RunKey = NamedTuple("RunKey", ratio: float, cooling: str, seed: int)`; `run_keys(spec) -> list[RunKey]`, ordered ratio, then seed, then cooling in spec order (both coolings of one design set run back to back, so the second reads the first's maps from the cache).
  - `requirements_for(spec, ratio, cooling) -> Requirements` (top = `wheel_rpm * ratio`, base = `top * base_share`, torque = `peak_power_w / (base * 2 pi / 60)`); `settings_for(spec, seed) -> SearchSettings`.
  - `run_hash(req, settings) -> str`: sha256 hex of `req.model_dump_json()`, `repr(settings)`, `srmapp.__version__`, `srmcore.__version__`.
  - `design_line(evaluation, key, run_hash, seconds) -> dict` with exactly: `kind` "design", `ratio`, `cooling`, `seed`, `run_hash`, `id`, `pole_set` ("ns/nr"), `od_m`, `stack_m`, `design` (`json.loads(evaluation.design.to_json())`), `status`, `error`, `feasible`, `mass_kg`, `rated_continuous_kw_per_kg`, `rated_peak_kw_per_kg`, `nominal_continuous_kw_per_kg`, `nominal_peak_kw_per_kg`, `nominal_holds`, `hard_limit_failed`, `thermal_reason` and `thermal_which` (from `thermal_check`, "" when None), `failed_limits` (names with status fail), `not_run_limits`, `winding` (`turns`, `paths`, `current_a`, or null), `srmapp_version`, `srmcore_version`, `seconds`. Non-finite floats become null.
  - `summary_line(result, key, run_hash, skipped) -> dict`: `kind` "run", the key fields, `run_hash`, `sampled`, `dropped`, `stage1_rejected`, `limit_rejected`, `dropped_pole_sets`, `stopped`, `evaluated` (new this process), `skipped`.
  - `@dataclass(frozen=True) class DesignLine` with the `Rankable` attributes (null rated values read back as `nan`) plus `data: dict`; `DesignLine.from_dict(d)`.
  - `read_lines(path) -> list[dict]` (missing file: `[]`; a torn last line, no trailing `"\n"` or bad JSON, is dropped; a bad line elsewhere raises `ValueError` naming the line number); `repair_tail(path) -> None` (truncates to the last `"\n"`); `append_line(path, line: dict) -> None` (one write, flush, fsync).

- [ ] **Step 1: Write the failing tests** in `tests/app/test_app_bike_search.py`:
  - `test_requirements_for_matches_bound_share_bike`: a spec with the Global Constraints numbers gives, for ratio 12, `requirements_for(...) == bike(12.0)` from `examples/bound_share.py` (import it with `sys.path` set to `examples`) apart from `cooling`, which is the spec's.
  - `test_spec_rejects_derived_fields`: `requirements` with `max_speed_rpm` or `settings` with `seed` raises `pydantic.ValidationError`.
  - `test_run_keys_order`: ratios (8, 15), seeds (0, 1), coolings jacket and jacket_spray give 8 keys, first four all ratio 8, cooling alternating jacket, jacket_spray.
  - `test_run_hash_changes_with_requirements_and_settings`: changing `peak_power_w` or `shortlist` changes the hash; the same inputs give the same hash.
  - `test_design_line_round_trip`: an `Evaluation` with NaN rated values and a `nominal_check` that holds gives a line that passes `json.dumps(line, allow_nan=False)`, has null rated values, and `DesignLine.from_dict(line)` has `nominal_holds is True` and `math.isnan(rated_continuous_kw_per_kg)`.
  - `test_read_lines_drops_torn_tail_and_repair_truncates`: a file with two lines and `'{"kind": "des'` gives 2 records; after `repair_tail` the file ends with `"\n"` and has 2 lines.
  - `test_read_lines_bad_middle_line_raises`: a bad line 2 of 3 raises `ValueError` matching `"line 2"`.
- [ ] **Step 2: Run** `PYTHONPATH=src .venv/bin/python -m pytest tests/app/test_app_bike_search.py -q`; expected: FAIL (module missing).
- [ ] **Step 3: Implement** the names above in `src/srmapp/bike_search.py`.
- [ ] **Step 4: Run** the same command; expected: PASS.
- [ ] **Step 5: Commit** `git add src/srmapp/bike_search.py tests/app/test_app_bike_search.py && git commit -m "bike_search: spec file, design and run lines, output-directory I/O"`.

---

### Task 3: `run` command with resume, lock and stop signal

**Files:**
- Modify: `src/srmapp/bike_search.py` (`run_all`, `main`)
- Test: `tests/app/test_app_bike_search.py`

**Interfaces:**
- Consumes: Task 1 `run_search(on_evaluation=, done=)`, `PriorEvaluation`; Task 2 everything.
- Produces:
  - `run_all(spec: BikeSpec, out_dir: Path, *, cache_dir: Path, workers: int | None, stop: Callable[[], bool]) -> bool` (True when every run key has a summary line; False when stopped). For each key: skip it if a `run` line with that key exists; refuse (`SystemExit` with a message naming the key and "run_hash") if any line of that key has another `run_hash`; else call `run_search(requirements_for(...), settings_for(...), workers=, cache_dir=, cancel=stop, on_evaluation=..., done={id: PriorEvaluation(status, feasible, error)})`; the callback appends `design_line` unless `stop()` is true; the summary line is appended only when the result is not `cancelled` and `stop()` is false. Prints one line per design and per run (`flush=True`) for journald.
  - `main(argv: list[str] | None = None) -> None`: `run SPEC OUT_DIR [--cache-dir DIR] [--workers N]` and `report OUT_DIR` (Task 4). `--cache-dir` defaults to `OUT_DIR/cache`; a resolved path under `/tmp` is refused. Takes `fcntl.flock(LOCK_EX | LOCK_NB)` on `OUT_DIR/lock` (else exit "another bike search holds OUT_DIR/lock"), calls `repair_tail`, installs SIGTERM and SIGINT handlers that set the stop flag, runs `run_all`, and on a stop exits with `128 + signum`. `logging.basicConfig(level=INFO)` so the batch-boundary tracebacks reach the journal.

- [ ] **Step 1: Write the failing tests** (patch `srmapp.pipeline.evaluate_stage2` with a recording fake as in `tests/app/test_app_pipeline.py`; helper `_spec(tmp_path, **kw)` with `wheel_rpm` 9000, `base_share` 1/3, ratio 1, `peak_power_w` 630, settings `n_candidates` 12 and `shortlist` 3, two coolings `jacket` ({}) and `jacket_spray` (`end_spray` inlet 60 degC, 1e-5 m3/s); it must give at least 3 stage-1-passing designs):
  - `test_run_writes_one_line_per_design_and_a_summary_per_run`: 2 keys x 3 design lines plus 2 run lines; every line passes `json.loads`.
  - `test_coolings_share_the_designs`: the design ids of the jacket run equal those of the jacket_spray run (fake always feasible), and the fake saw `req.cooling.end_spray` set on the second run only.
  - `test_resume_after_partial_run_writes_no_duplicates`: stop after the first design line (a `stop` that turns true inside the second fake call); a second `run_all` evaluates the remaining designs only; the final file has no repeated (key, id) and its ids equal an uninterrupted run's ids, in order.
  - `test_finished_output_is_not_rerun`: a second `run_all` on a finished directory makes no `evaluate_stage2` call and leaves the file byte-equal.
  - `test_changed_spec_is_refused`: after a run, the same directory with `peak_power_w` 700 raises `SystemExit` whose message contains the run key and "run_hash".
  - `test_lock_refuses_second_process`: with `OUT_DIR/lock` held by `fcntl.flock` in the test, `main(["run", ...])` raises `SystemExit` with "another bike search".
  - `test_tmp_cache_dir_refused`: `--cache-dir /tmp/x` raises `SystemExit` naming `/tmp`.
  - `test_sigterm_writes_no_line_for_the_design_in_flight`: the fake for design 2 calls `os.kill(os.getpid(), signal.SIGTERM)` and returns status `"WorkerCrashed"`; `main` raises `SystemExit(128 + signal.SIGTERM)`; the file holds design 1's line only and no run line; the handlers are restored after the test.
- [ ] **Step 2: Run** `PYTHONPATH=src .venv/bin/python -m pytest tests/app/test_app_bike_search.py -q`; expected: the new tests FAIL.
- [ ] **Step 3: Implement** `run_all` and `main` as in Interfaces.
- [ ] **Step 4: Run** `PYTHONPATH=src .venv/bin/python -m pytest tests/app/test_app_bike_search.py tests/app/test_app_pipeline.py tests/app/test_app_layering.py -q`; expected: PASS.
- [ ] **Step 5: Commit** `git add src/srmapp/bike_search.py tests/app/test_app_bike_search.py && git commit -m "bike_search run: resume, lock, stop signal"`.

---

### Task 4: `report` command

**Files:**
- Modify: `src/srmapp/bike_search.py` (`winners`, `format_report`, the `report` branch of `main`)
- Test: `tests/app/test_app_bike_search.py`

**Interfaces:**
- Consumes: Task 1 `recommended`, `margin_sensitive`, `recommendation`, `search_notes`; Task 2 `read_lines`, `DesignLine`.
- Produces:
  - `winners(lines: list[dict]) -> dict[tuple[float, str], Winner]`, one entry per (ratio, cooling), the seeds pooled (design lines deduplicated by id, first kept). `@dataclass(frozen=True) class Winner: winner: DesignLine | None` (`recommendation`), `lightest: DesignLine | None` (`recommended[0]`), `margin_sensitive: tuple[DesignLine, ...]`, `notes: tuple[str, ...]` (`search_notes`), `evaluated: int`, `seeds_finished: tuple[int, ...]` (seeds with a run line), `stopped: tuple[str, ...]` (non-empty `stopped` of the run lines).
  - `format_report(winners) -> str`: one column per (ratio, cooling), ratios ascending, coolings in first-seen order; rows: winner id and seed, pole set, OD mm, stack mm, mass kg, rated continuous and peak kW/kg, nominal continuous and peak kW/kg, designs evaluated, seeds finished, stopped. A column with no winner shows "none" and, when `margin_sensitive` is not empty, "lighter designs fail only the rated set:" with their ids and the lightest recommended id. The notes follow the table once each.

- [ ] **Step 1: Write the failing tests:**
  - `test_winner_rule_equals_search_result`: from the Evaluation sets of the Task 1 rule test, `design_line` then `DesignLine.from_dict` give a winner id equal to `SearchResult(...).recommendation.id`, and the margin-sensitive set gives `winner is None` with the same ids as `margin_sensitive()`.
  - `test_winners_pool_seeds_per_ratio_and_cooling`: hand-built lines for ratios 8 and 15, two coolings, seeds 0 and 1: the lightest feasible finite design over both seeds wins each column; an id repeated across seeds counts once.
  - `test_report_lists_ratios_side_by_side`: `format_report` output has a header with "8 / jacket" before "15 / jacket", a "none" column for a ratio without a feasible design, and `PEAK_BAND_NOTE` once.
  - `test_report_ignores_torn_tail`: `main(["report", dir])` on a directory whose last line is torn prints the report and exits 0.
- [ ] **Step 2: Run** `PYTHONPATH=src .venv/bin/python -m pytest tests/app/test_app_bike_search.py -q -k "winner or report"`; expected: FAIL.
- [ ] **Step 3: Implement** `winners` and `format_report` with the Task 1 functions only (no copy of the rule); `report` takes no lock and never writes.
- [ ] **Step 4: Run** `PYTHONPATH=src .venv/bin/python -m pytest tests/app/test_app_bike_search.py -q`; expected: PASS.
- [ ] **Step 5: Commit** `git add src/srmapp/bike_search.py tests/app/test_app_bike_search.py && git commit -m "bike_search report: each ratio's winner side by side"`.

---

### Task 5: Spec files, run guide, version, CLAUDE.md

**Files:**
- Create: `examples/bike_search_smoke.json` (part 5: ratios [15], seeds [0], coolings `jacket` {} and `jacket_spray` {`end_spray`: inlet 60 degC, 1e-5 m3/s}, settings `n_candidates` 8, `shortlist` 2, `preset` "screening")
- Create: `examples/bike_search.json` (part 6: ratios [8, 12, 15], seeds [0, 1], the same two coolings, settings `preset` "screening", `n_candidates` 200, `shortlist` 12, `per_pole_set` 3)
- Create: `docs/bike-search.md` (run guide, at most one page)
- Modify: `src/srmapp/__init__.py` (`__version__ = "0.13.0"`), `CLAUDE.md` (one short paragraph after the rating speed-up text, plus the two commands in the Commands block)
- Test: `tests/app/test_app_bike_search.py`

- [ ] **Step 1: Write the failing test** `test_example_specs_load`: both example files parse as `BikeSpec`; the smoke spec gives 2 run keys, the full spec 12; `requirements_for(full, 12, "jacket")` equals `bike(12.0)` apart from cooling.
- [ ] **Step 2: Run** `PYTHONPATH=src .venv/bin/python -m pytest tests/app/test_app_bike_search.py::test_example_specs_load -q`; expected: FAIL (files missing).
- [ ] **Step 3: Write the two spec files and the guide.** `docs/bike-search.md` holds: what one run key is, the line and run-line fields (point to `design_line`), that the two coolings share maps and the ratios do not, the launch line, watch and stop commands, resume ("run the same command again"), the report command, and that a changed spec needs a new output directory. Launch line, from the repository root:

```bash
systemd-run --user --unit=bike-smoke --collect -p WorkingDirectory=$PWD -p KillMode=mixed \
  -p TimeoutStopSec=600 -p MemoryMax=24G -p OOMPolicy=continue --setenv=PYTHONPATH=src \
  .venv/bin/python -u -m srmapp.bike_search run examples/bike_search_smoke.json runs/bike-smoke --cache-dir cache-bike
journalctl --user -u bike-smoke -f           # watch
systemctl --user stop bike-smoke             # stop; run the same line again to resume
.venv/bin/python -m srmapp.bike_search report runs/bike-smoke
```

  `KillMode=mixed` sends SIGTERM to the main process only, so it cancels the pool itself; the part 6 line is the same with `--unit=bike-search`, `examples/bike_search.json` and `runs/bike-search`. The guide states the time scale from the measured 3298 s screening rating of the 8/6 (one rated design is about an hour; part 6 has 12 run keys of up to 12 designs each) and that the iron-loss factor at high power and the current-limit grid are open before part 6 (roadmap).
- [ ] **Step 4: Bump** `srmapp.__version__` to "0.13.0" and add the CLAUDE.md paragraph (command, line file, resume rule, cooling shares maps and ratios do not, guide path).
- [ ] **Step 5: Run** the fast app suite `PYTHONPATH=src .venv/bin/python -m pytest tests/app tests/web -m "not slow" -q -x`; expected: PASS (web tests read `srmapp.__version__` dynamically).
- [ ] **Step 6: Commit** `git add examples/bike_search_smoke.json examples/bike_search.json docs/bike-search.md src/srmapp/__init__.py CLAUDE.md tests/app/test_app_bike_search.py && git commit -m "Bike search spec files, run guide, srmapp 0.13.0"`.

---

## After the merge (not tasks)

- PR to main, CI green; then `docs/reports/bike-v1-4.md` from `docs/reports/TEMPLATE.md` and its row in `docs/reports/README.md`, straight to main.
- Project doc (Notion history page) and tracker rows by the session that merges; part 5 (smoke) is the next owner-started run with the launch line above.

## Self-review

- Coverage: requirements JSON in (Task 2 `BikeSpec`), maps shared over cooling (Task 2 order, Task 3 test; ratios checked not to share), one line per design (Tasks 2, 3), resume (Tasks 1, 3), systemd-run (Task 5), report with the same rule (Tasks 1, 4), run summary line (Tasks 2, 3).
- Names: `PriorEvaluation`, `Rankable`, `recommended`, `margin_sensitive`, `recommendation`, `search_notes`, `RunKey`, `design_line`, `summary_line`, `DesignLine`, `read_lines`, `repair_tail`, `append_line`, `run_all`, `winners`, `Winner`, `format_report`, `main` are used with one meaning throughout.
- Review Focus lines each have a test: torn tail (Task 2, Task 4), duplicates (Task 3), changed spec (Task 3), lock (Task 3), SIGTERM and `/tmp` (Task 3).
