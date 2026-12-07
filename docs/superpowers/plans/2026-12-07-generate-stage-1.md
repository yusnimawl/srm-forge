# Generate stage 1 (Generate page, gallery, study lane, CLI client, import) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Move the bike search into the web app as a generic study on a third job lane, with a Generate page, a live gallery, a thin HTTP client in place of the direct-run CLI, and an import of the `runs/bike-full` folder. The physics does not change.

**Architecture:** `srmapp.study` takes over the run engine from `srmapp.bike_search` (spec, run keys, `run_all`, finalist rating, setup export, winners) and gains `on_line`/`on_current` callbacks, new design-line fields and the binding rule. `srmweb` stores a study record (schema v4) and a study folder that holds the same `search.jsonl` as today. It runs one `study` job at a time on a new `study` lane, with its own cache directory, and serves study routes plus an SSE stream of progress and design lines. `bike_search` keeps the `BikeSpec` loader and becomes a `urllib` client of those routes. `web/` gets `/generate`, `/studies` and `/studies/:id`.

**Tech Stack:** Python 3.12+ (Pydantic, FastAPI, sqlite3, urllib, http.cookiejar), React 19, Vite, TypeScript, Tailwind v4, shadcn `base-nova` (Base UI), TanStack Query, react-plotly.js, Vitest.

**Spec:** `docs/superpowers/specs/2026-12-07-generate-programme-design.md`. Implement section 6 only, with 6.2.1 (margin), and builder's calls B1 to B10 and B19 (section 11). Section 6.2.2 Pareto-spread finalists is stage 2 and is NOT in this plan: stage 1 keeps `pipeline.finalists` (top N by EM peak kW/kg).

## Global Constraints

- Python >= 3.12. CI runs on Linux only, on 3.12 and 3.14. The fast suite stays under 30 min; it runs as four parts (`turns`, `evaluate`, `app`, `rest`), and this plan adds an estimated 1 to 2 min to `app` and `rest`. All fast tests use a fake evaluator (monkeypatched `run_search` and `evaluate_design`). No FE solve in a fast test.
- Layering (`tests/app/test_app_layering.py`): `srmcore` never imports `srmapp`; `srmapp` never imports `srmweb`; `srmweb` never imports gmsh, ngsolve, netgen or skfem. The CLI client uses `urllib.request` and `http.cookiejar` only.
- `web/src/api/schema.ts` is generated, never hand-edited: `python -m srmweb.openapi web/openapi.json; cd web; npm run gen:api`.
- Store migration v3 to v4 adds the `studies` table and its index only (as `_V2_TO_V3` did). A v2 file migrates through v3 to v4.
- Versions: srmapp 0.18.1 to 0.19.0, srmweb 0.12.5 to 0.13.0, `web/` 0.12.1 to 0.13.0. srmcore stays 0.8.0. Do the bumps in Task 10, after the code that writes lines is final.
- A default study must keep today's run hash: `run_hash(req, settings)` of a converted `BikeSpec` equals the old bike search's for the same srmapp version.
- No accuracy-for-speed trade: a study uses the same presets, grids, winding scan, limits and rating as a case evaluation.
- Web: dark Graphite theme only; no blue colour literal or Tailwind blue/sky/indigo/cyan class (`web/src/lib/noBlue.test.ts`); colour scales use `INFERNO_SCALE` (`web/src/lib/inferno.ts`), series use `LINE_COLORS`, every Plotly plot uses `plotTheme` (`web/src/components/PlotlyPlot.tsx`).
- Every web task: first load the skills `shadcn` and `modern-web-guidance` with the Skill tool if they are listed; otherwise read `.claude/skills/shadcn/SKILL.md` and `.claude/skills/modern-web-guidance/SKILL.md`. Follow them (FieldGroup/Field forms, ToggleGroup for 2 to 7 options, Sheet with SheetTitle, semantic tokens, `render` prop for Base UI custom triggers). Add shadcn components with `npx shadcn@latest add <name>` in `web/`, never by hand.
- Owner-facing text (page lead, gallery note, form warnings): plain names, short, accuracy stated against the 10 to 15 % target; style rules in `docs/writing-plan.md`.
- Comments explain the code as it is now, never task or plan history.
- Ad-hoc scripts that build maps or scan windings need `if __name__ == "__main__":`.
- In a git worktree, run tests with `PYTHONPATH=src` (the shared `.venv` imports the main checkout otherwise).
- While the `bike-full` service runs, run only the test files a task touches (and `tests/app/test_app_layering.py`), never the whole suite locally; CI runs the whole suite. The search's memory reached its 20 GB soft limit (2026-12-07: 7297 soft-limit events, no kill, no swap), so about 10 GB is left at its peaks.
- While the `bike-full` service runs (until its log shows the last ratio rated, about Tue 8 Dec 2026), nothing in this plan changes Python code in the main checkout: no merge, no pull of code into `/home/server/srm-forge`. Its spawn workers import `srmapp` from that checkout, so a merge mid-run would mix two code versions in one search.

## Review Focus

1. A study folder whose `search.jsonl` ends in a torn line (the service was killed mid-write): the designs route and SSE must serve every whole line and no error, and a resume must repair the tail and skip finished designs. Test in Task 6 (`test_designs_route_ignores_torn_tail`) and Task 5 (`test_study_job_repairs_tail_and_resumes`).
2. An SSE reconnect with `after=N` while the job appends lines: no line twice, none missing. Test in Task 6 (`test_events_after_resends_nothing_seen`).
3. An imported study with `spec: null`: the setup, case and resume routes answer 409 with a reason, never 500; outline, DXF and the gallery still work. Test in Task 7 (`test_null_spec_routes_refuse_cleanly`).
4. Old design lines without the stage-1 fields (all 79 lines of `runs/bike-full`): the API serves them with nulls and every card shows "–". Tests in Task 6 (`test_design_line_out_accepts_old_line`) and Task 9 (`study.test.ts` "old line").
5. A study and an Evaluate running together: the study uses `SRMWEB_STUDY_CACHE`, never `SRMWEB_CACHE_DIR`, so stroke pruning cannot delete Evaluate's strokes. Test in Task 5 (`test_study_job_uses_study_cache`).

---

### Task 1: `srmapp.study` takes over the run engine, with equal run hashes

**Files:**
- Create: `src/srmapp/study.py`
- Modify: `src/srmapp/bike_search.py` (keeps `BikeSpec`, `main`; everything else moves), `src/srmapp/pipeline.py:193-204,264-268` (`run_search` gains `on_candidate`)
- Create: `tests/app/test_app_study.py`
- Modify: `tests/app/test_app_bike_search.py`, `tests/app/test_app_loss_only.py` (imports and monkeypatch targets move to `srmapp.study`)

**Interfaces:**
- Produces (all in `srmapp.study`):
  - `class SpeedSweep(BaseModel)` (frozen, `extra="forbid"`): `wheel_rpm: float` (gt 0), `base_share: float` (gt 0, le 1), `ratios: tuple[float, ...]` (non-empty, positive).
  - `class StudySpec(BaseModel)` (frozen, `extra="forbid"`): `name: str` (min length 1), `requirements: dict`, `speed: SpeedSweep | None = None`, `coolings: dict[str, CoolingSetup]` (non-empty, names `[a-z0-9_]+`), `seeds: tuple[int, ...]` (non-empty), `settings: dict = {}`, `margin: float | None = Field(None, ge=1.0, le=1.3)`, `finalists: int = Field(5, ge=1, le=10)`, `preset_name: Literal["bike"] | None = None`.
  - `STUDY_SETTING_KEYS = SETTING_KEYS + ("pole_sets", "materials")`; `SETTING_KEYS`, `DERIVED` move here unchanged.
  - `RunKey(ratio, cooling, seed)`, `run_keys(spec: StudySpec) -> list[RunKey]`, `requirements_for(spec: StudySpec, ratio: float, cooling: str) -> Requirements`, `settings_for(spec: StudySpec, seed: int) -> SearchSettings`, `run_hash(req, settings) -> str`.
  - `design_line`, `summary_line`, `DesignLine`, `read_lines`, `repair_tail`, `append_line`, `finalist_inputs(spec: StudySpec, line) -> CaseInputs`, `rate_finalists`, `export_setups(spec: StudySpec, out_dir) -> list[Path]`, `Winner`, `winners`, `format_report`, `stroke_files`, `prune_strokes`, `take_snapshot`, `end_snapshot`, `disk_low`, `MIN_FREE_BYTES`, `LOW_DISK`, `OUTPUT`, `SNAPSHOT`, `TRANSIENT_STATUSES`, `MAX_RATING_ATTEMPTS`, `VOLATILE_ROOT` (moved unchanged unless named below).
  - `run_all(spec: StudySpec, out_dir: Path, *, cache_dir: Path, workers: int | None, stop: Callable[[], bool], keep_strokes: bool = False, on_line: Callable[[dict], None] | None = None, on_current: Callable[[dict | None, int, int], None] | None = None) -> bool`. `on_line(line)` after every appended line (design, run, rated, interrupted). `on_current(design_json, points_done, points_total)` while a design or finalist is mapped; `design_json` is `Design.to_json()` parsed, `None` between designs.
  - `class RunHashMismatch(ValueError)`; `check_run_hashes(spec: StudySpec, out_dir: Path) -> str | None` (the message, or None when every line matches).
  - `class StudyLocked(RuntimeError)`; `lock_folder(out_dir: Path)` context manager (the `fcntl.flock` of today's `_run`).
  - `check_cache_dir(path: Path) -> Path` (resolved; `ValueError` under `VOLATILE_ROOT`).
  - In `srmapp.bike_search`: `BikeSpec.to_study(self, name: str) -> StudySpec`.
  - In `srmapp.pipeline`: `run_search(..., on_candidate: Callable[[Design], None] | None = None)`, called with `candidate.design` just before `evaluate_stage2` for a design not in `done`.

Rules the implementer cannot infer:
- With `speed` set, `requirements` must not hold any key of `DERIVED`; `requirements_for` derives them as `BikeSpec` does today. With `speed` None, `requirements` must hold `base_speed_rpm` and `max_speed_rpm` and must not hold `peak_torque_nm` or `cooling`; `run_keys` uses ratio `1.0`; `requirements_for` sets `peak_torque_nm = peak_power_w / (base * 2π/60)` and the cooling.
- `settings_for` always adds `thermal=False, loss_only=True` (every study is a loss-only search with rated finalists), turns `materials` (a dict) into `RegionMaterials` and `pole_sets` into a tuple of 3-tuples.
- `BikeSpec.to_study` raises `ValueError("only a loss-only bike spec converts to a study")` when `loss_only` is false, and sets `speed=SpeedSweep(wheel_rpm, base_share, ratios)`, `preset_name="bike"`, `margin=None`.
- `run_all` raises `RunHashMismatch` (not `SystemExit`) with today's message text. `print` calls go away; `_log.info` keeps the text.

- [ ] **Step 1: Write the failing tests** in `tests/app/test_app_study.py`

```python
def old_hash(bike: BikeSpec, ratio, cooling, seed):
    # the pre-move formula, written out so the check survives version bumps
    top = bike.wheel_rpm * ratio; base = top * bike.base_share
    req = Requirements(**{**bike.requirements, "peak_torque_nm": bike.requirements["peak_power_w"] / (base * 2 * math.pi / 60),
                          "base_speed_rpm": base, "max_speed_rpm": top, "cooling": bike.coolings[cooling]})
    st = SearchSettings(**{**bike.settings, "thermal": False, "loss_only": True, "seed": seed})
    h = hashlib.sha256()
    for part in (req.model_dump_json(), repr(st), SRMAPP_VERSION, srmcore.__version__):
        h.update(part.encode()); h.update(b"\0")
    return h.hexdigest()

@pytest.mark.parametrize("name", ["bike_search.json", "bike_search_smoke.json"])
def test_bike_example_keeps_run_hashes(name):
    bike = BikeSpec.model_validate_json((EXAMPLES / name).read_text())
    study = bike.to_study("x")
    assert [tuple(k) for k in run_keys(study)] == [(r, c, s) for r in bike.ratios for s in bike.seeds for c in bike.coolings]
    for k in run_keys(study):
        assert run_hash(requirements_for(study, k.ratio, k.cooling), settings_for(study, k.seed)) == old_hash(bike, *k)

def test_study_spec_refusals():
    with pytest.raises(ValidationError, match="requirements"):   # derived key with a ratio sweep
        StudySpec(**{**SWEEP, "requirements": {**REQ, "max_speed_rpm": 1.0}})
    with pytest.raises(ValidationError):                        # one speed without base and top
        StudySpec(**{**SWEEP, "speed": None})
    with pytest.raises(ValidationError, match="settings"):
        StudySpec(**{**SWEEP, "settings": {"seed": 3}})
    with pytest.raises(ValueError, match="loss-only"):
        BikeSpec(**{**BIKE, "loss_only": False}).to_study("x")

def test_one_speed_study_has_ratio_one():
    s = StudySpec(**{**SWEEP, "speed": None, "requirements": {**REQ, "base_speed_rpm": 3000.0, "max_speed_rpm": 9000.0}})
    assert {k.ratio for k in run_keys(s)} == {1.0}
    assert requirements_for(s, 1.0, "jacket").peak_torque_nm == pytest.approx(30_000 / (3000 * 2 * math.pi / 60))

def test_run_all_reports_lines_and_current(tmp_path, fake_search):   # fake_search: monkeypatched run_search/evaluate_design
    lines, current = [], []
    assert run_all(STUDY, tmp_path, cache_dir=tmp_path / "c", workers=1, stop=lambda: False,
                   on_line=lines.append, on_current=lambda d, i, n: current.append(d))
    assert [d["kind"] for d in lines] == [d["kind"] for d in read_lines(tmp_path / OUTPUT)]
    assert any(d is not None for d in current)

def test_run_all_raises_run_hash_mismatch(tmp_path, fake_search):
    run_all(STUDY, tmp_path, cache_dir=tmp_path / "c", workers=1, stop=lambda: False)
    other = STUDY.model_copy(update={"settings": {**STUDY.settings, "shortlist": 99}})
    assert check_run_hashes(other, tmp_path) is not None
    with pytest.raises(RunHashMismatch, match="another run_hash"):
        run_all(other, tmp_path, cache_dir=tmp_path / "c", workers=1, stop=lambda: False)

def test_lock_folder_refuses_second_holder(tmp_path):
    with lock_folder(tmp_path):
        with pytest.raises(StudyLocked):
            with lock_folder(tmp_path): pass

def test_check_cache_dir_refuses_volatile(tmp_path, monkeypatch):
    monkeypatch.setattr("srmapp.study.VOLATILE_ROOT", tmp_path)
    with pytest.raises(ValueError, match="persistent"):
        check_cache_dir(tmp_path / "c")
```

`fake_search` is a fixture in `test_app_study.py`: it builds `Evaluation`s the way `tests/app/test_app_bike_search.py` already does and monkeypatches `srmapp.study.run_search` and `srmapp.study.evaluate_design`; its `run_search` stub calls `on_candidate` and `point_progress`. Add `test_run_search_calls_on_candidate` in `tests/app/test_app_pipeline.py` beside the existing `run_search` tests (patched `evaluate_stage2`): called once per new design, never for a design in `done`.

- [ ] **Step 2: Run to verify they fail**

Run: `python -m pytest tests/app/test_app_study.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'srmapp.study'`.

- [ ] **Step 3: Move the engine to `src/srmapp/study.py`** with the signatures above; add `on_candidate` to `run_search`; keep `BikeSpec` and `main` in `bike_search.py` (it imports from `srmapp.study`; `_run` calls `run_all(spec.to_study(...))` until Task 8 replaces it). Change the existing tests' imports and every `monkeypatch.setattr("srmapp.bike_search.X", ...)` to `srmapp.study.X`; `run_all`/`export_setups`/`finalist_inputs` calls get `spec().to_study("t")`. No re-exports from `bike_search`.

- [ ] **Step 4: Run the app tests**

Run: `python -m pytest tests/app/test_app_study.py tests/app/test_app_bike_search.py tests/app/test_app_loss_only.py tests/app/test_app_layering.py -m "not slow" -q`
Expected: all PASS.

- [ ] **Step 5: Commit** `refactor(srmapp): move the bike search engine to srmapp.study as a generic StudySpec`

---

### Task 2: Margin slider sets the stack target only (`stack_target_override`)

**Files:**
- Modify: `src/srmapp/pipeline.py:29-60` (`SearchSettings`), `src/srmapp/study.py` (`run_hash`, `settings_for`, `StudySpec` validator)
- Test: `tests/app/test_app_study.py`

**Interfaces:**
- Consumes: Task 1 `settings_for`, `run_hash`, `StudySpec.margin`.
- Produces: `SearchSettings.stack_target_override: float | None = field(default=None, repr=False)`; `stack_target` returns None without `stack_solve`, else the override when set, else today's formula. `run_hash` appends one extra hashed part `f"stack_target_override={v!r}"` only when the override is not None. `settings_for` sets the override to `spec.margin` only when `spec.margin` is not None and `abs(spec.margin - formula) > 1e-9` (the formula's float is 1.2320000000000002 for 10JNEX900). `StudySpec` refuses `margin` without `settings["stack_solve"]` true (field error on `margin`). Feasibility keeps `resolved_margin`.

- [ ] **Step 1: Write the failing tests**

```python
def test_default_margin_keeps_hash_and_target():
    a = settings_for(STUDY, 0)
    b = settings_for(STUDY.model_copy(update={"margin": 1.232}), 0)
    assert a.stack_target_override is None and b.stack_target_override is None
    assert run_hash(REQ_8, a) == run_hash(REQ_8, b)
    assert a.stack_target == pytest.approx(1.232)

def test_margin_moves_stack_target_not_feasibility():
    s = settings_for(STUDY.model_copy(update={"margin": 1.15}), 0)
    assert s.stack_target == 1.15
    assert s.resolved_margin == pytest.approx(1.05)
    assert run_hash(REQ_8, s) != run_hash(REQ_8, settings_for(STUDY, 0))

def test_override_is_ignored_without_stack_solve():
    assert SearchSettings(stack_target_override=1.2).stack_target is None

def test_margin_needs_stack_solve():
    with pytest.raises(ValidationError, match="margin"):
        StudySpec(**{**SWEEP, "margin": 1.2, "settings": {"preset": "screening"}})
```

- [ ] **Step 2: Run to verify they fail**

Run: `python -m pytest tests/app/test_app_study.py -k "margin or override" -v`
Expected: FAIL (`unexpected keyword argument 'stack_target_override'`).

- [ ] **Step 3: Implement** as in the Interfaces block. The `repr=False` keeps `repr(settings)` byte-equal to today for every default study.

- [ ] **Step 4: Run** `python -m pytest tests/app/test_app_study.py tests/app/test_app_bike_search.py -m "not slow" -q` — Expected: PASS (Task 1's hash test still passes).

- [ ] **Step 5: Commit** `feat(srmapp): SearchSettings.stack_target_override for the study margin`

---

### Task 3: Design-line fields and the binding rule

**Files:**
- Modify: `src/srmapp/study.py` (`design_line`, new `binding`, callers in `run_all` and `rate_finalists`)
- Test: `tests/app/test_app_study.py`

**Interfaces:**
- Consumes: `Evaluation.envelope` (`speeds_rpm`, `torque`, `power`), `Evaluation.torque_ratio`, `.power_ratio`, `.limits`, `.thermal_check` (`reason`, `which`, `rpm`, `headroom_k`), `srmapp.sizing.estimates.active_length`.
- Produces:
  - `design_line(ev, key, rhash, seconds, *, req: Requirements, margin: float, kind="design", loss_only=False, rank=None) -> dict` with the new fields `torque_nm` (envelope torque at the speed nearest `req.base_speed_rpm`, as `evaluate.py:324` picks it), `power_w` (envelope power at the last speed, the top speed), `torque_ratio`, `power_ratio`, `length_m` (`active_length(ev.design.machine)`), `thermal_rpm` (`check.rpm`), `binding` (`binding(line, req, margin)`). All pass through `_num`; no envelope gives None.
  - `binding(line: dict, req: Requirements, margin: float) -> str`, `HEADROOM_K = 20.0`.
  - Infeasible, first that applies: `failed_limits[0]` (e.g. `"rotor_stress"`); a status other than `"ok"` (`"no winding"` for `no_winding`, else the status); the thermal reason as `"no stroke at 19890 r/min"` / `"hot spot at 6630 r/min"` (`NO_STROKE`, `HOT_SPOT_ABOVE`; `{rpm:.0f}`); `"torque"` or `"power"`, whichever ratio is lower, when it is below `margin`; `"OD"`, `"length"`, `"mass"` when over its limit; else `"infeasible"`.
  - Feasible: the name with the smallest headroom fraction among `"torque"` (`torque_ratio / margin - 1`), `"power"` (`power_ratio / margin - 1`), `"OD"` (`1 - od_m / max_outer_diameter_m`), `"length"` (`1 - length_m / max_length_m`), `"mass"` (`1 - mass_kg / max_mass_kg`), `"thermal"` (`thermal_headroom_k / HEADROOM_K`, only on a rated line). A limit that is None or a value that is None is skipped; with nothing left, `""`.
  - `run_all` and `rate_finalists` pass `req=requirements_for(...)` and `margin=settings.resolved_margin`.

- [ ] **Step 1: Write the failing tests** (hand-made lines; `LIM = Requirements(..., max_outer_diameter_m=0.2, max_length_m=0.18, max_mass_kg=None)`)

```python
@pytest.mark.parametrize("over, want", [
    ({"feasible": False, "failed_limits": ["rotor_stress"], "status": "no_winding"}, "rotor_stress"),
    ({"feasible": False, "status": "no_winding"}, "no winding"),
    ({"feasible": False, "thermal_reason": "no stroke", "thermal_rpm": 19890.4}, "no stroke at 19890 r/min"),
    ({"feasible": False, "torque_ratio": 1.01, "power_ratio": 1.2}, "torque"),
    ({"feasible": False, "length_m": 0.19}, "length"),
    ({"feasible": True, "torque_ratio": 1.30, "power_ratio": 1.10, "od_m": 0.15}, "power"),
    ({"feasible": True, "torque_ratio": 1.30, "power_ratio": 1.30, "od_m": 0.199}, "OD"),
    ({"feasible": True, "kind": "rated", "thermal_headroom_k": 1.0}, "thermal"),
])
def test_binding_rule(over, want):
    assert binding({**BASE_LINE, **over}, LIM, 1.05) == want
```

`BASE_LINE` is feasible-neutral: status `"ok"`, empty limit lists, ratios 1.5, `od_m` 0.1, `length_m` 0.1, `mass_kg` 5, no thermal fields. Use the real `NO_STROKE` and `HOT_SPOT_ABOVE` constants from `srmapp.thermal` for `thermal_reason`.

```python
def test_design_line_new_fields(ev_ok):   # ev_ok: fixture Evaluation with a 3-speed Envelope
    d = design_line(ev_ok, RunKey(8.0, "jacket", 0), "h", 1.0, req=REQ_8, margin=1.05)
    assert d["torque_nm"] == ev_ok.envelope.torque[0] and d["power_w"] == ev_ok.envelope.power[-1]
    assert d["length_m"] == pytest.approx(active_length(ev_ok.design.machine))
    assert d["binding"] in ("torque", "power", "OD", "length", "mass")
    assert design_line(dataclasses.replace(ev_ok, envelope=None), RunKey(8.0, "jacket", 0), "h", 1.0,
                       req=REQ_8, margin=1.05)["torque_nm"] is None
```

- [ ] **Step 2: Run** `python -m pytest tests/app/test_app_study.py -k "binding or new_fields" -v` — Expected: FAIL (`binding` not defined).
- [ ] **Step 3: Implement** `binding` and the fields as above.
- [ ] **Step 4: Run** `python -m pytest tests/app -m "not slow" -k "study or bike or loss_only" -q` — Expected: PASS.
- [ ] **Step 5: Commit** `feat(srmapp): torque, power, length and binding limit on each design line`

---

### Task 4: Store schema v4, study settings and study folders

**Files:**
- Modify: `src/srmweb/store.py`, `src/srmweb/config.py`
- Test: `tests/web/test_web_store.py`, `tests/web/test_web_config.py`

**Interfaces:**
- Produces:
  - `SCHEMA_VERSION = 4`; `_V3_TO_V4 = ("CREATE TABLE studies (id TEXT PRIMARY KEY, name TEXT NOT NULL, origin TEXT NOT NULL, spec TEXT, job_id TEXT, dir TEXT NOT NULL, created TEXT NOT NULL)", "CREATE INDEX studies_job ON studies (job_id)")`; `_SCHEMA` gains the same two statements. `spec` is nullable (an import may have none; spec section 6.6). Open rules: 0 or 1 → `_SCHEMA`; 2 → `_V2_TO_V3 + _V3_TO_V4`; 3 → `_V3_TO_V4`.
  - `CASE_ORIGINS` gains `"study"`; `RESULT_KINDS` gains `"study"`; `STUDY_ORIGINS = ("run", "import")`.
  - `Store.create_study(*, name: str, origin: str, spec: dict | None, root: Path) -> dict` (new id, `dir = root / id` resolved, folder created, record returned), `get_study(study_id) -> dict | None` (spec parsed), `list_studies() -> list[dict]` (newest first), `set_study_job(study_id, job_id) -> None`, `delete_study(study_id) -> bool` (record and folder; never the cache), `recent_design_seconds(preset: str, n: int = 20) -> list[float]` (the `seconds` of the last n `kind == "design"` lines over the folders of studies whose `spec.settings.preset` equals `preset`, newest study first; reads files with `srmapp.study.read_lines`).
  - `Settings` gains `study_dir: Path | None = None` and `study_cache: Path | None = None` (last fields, so positional construction in tests still works) and the methods `studies_path() -> Path` (`study_dir` or `db.parent / "studies"`) and `study_cache_path() -> Path` (`study_cache` or `Path(f"{cache_dir}-studies")`). `load_settings` reads `SRMWEB_STUDY_DIR` and `SRMWEB_STUDY_CACHE`.

- [ ] **Step 1: Write the failing tests**

```python
def test_v3_store_migrates_to_v4(tmp_path):
    # build a v3 file the way test_v2_store_migrates_to_v3 builds a v2 one, with one job and one case
    store = Store(path)
    assert _version(path) == 4
    assert store.get_job(job_id) is not None and store.get_case(case_id) is not None
    assert store.list_studies() == []

def test_v2_store_migrates_to_v4(tmp_path): ...   # the existing v2 fixture now ends at version 4

def test_study_record_and_folder(tmp_path):
    store = Store(tmp_path / "a.db")
    s = store.create_study(name="bike", origin="run", spec={"name": "bike"}, root=tmp_path / "studies")
    assert Path(s["dir"]).is_dir() and store.get_study(s["id"])["spec"] == {"name": "bike"}
    store.set_study_job(s["id"], "j1")
    assert store.get_study(s["id"])["job_id"] == "j1"
    assert store.delete_study(s["id"]) and not Path(s["dir"]).exists()

def test_recent_design_seconds_by_preset(tmp_path): # two studies, screening and full, lines with seconds
    assert store.recent_design_seconds("screening", 2) == [30.0, 20.0]

def test_study_paths_default_beside_db_and_cache(tmp_path):
    s = load_settings({"SRMWEB_DB": str(tmp_path / "a.db"), "SRMWEB_CACHE_DIR": str(tmp_path / "cache")})
    assert s.studies_path() == tmp_path / "studies" and s.study_cache_path() == tmp_path / "cache-studies"
```

Change the existing future-schema test (`tests/web/test_web_store.py:57`, `PRAGMA user_version = 4`) to version 5.

- [ ] **Step 2: Run** `python -m pytest tests/web/test_web_store.py tests/web/test_web_config.py -v` — Expected: FAIL.
- [ ] **Step 3: Implement** as in the Interfaces block.
- [ ] **Step 4: Run** the same command — Expected: PASS.
- [ ] **Step 5: Commit** `feat(srmweb): store schema v4 with studies, study dir and study cache settings`

---

### Task 5: Study job kind, `study` lane, progress and ETA

**Files:**
- Modify: `src/srmweb/jobs.py`, `src/srmweb/schemas.py` (`StudyRequest`, `JobOut.lane`)
- Test: `tests/web/test_web_jobs.py`, create `tests/web/test_web_study_job.py`

**Interfaces:**
- Consumes: Task 1 `run_all`, `lock_folder`, `check_cache_dir`, `repair_tail`, `LOW_DISK`, `MIN_FREE_BYTES`, `RunHashMismatch`; Task 4 `Store.get_study`, `recent_design_seconds`, `recent_rating_times`, `Settings.study_cache_path()`; `srmweb.cases.RATING_BUDGET_S`.
- Produces:
  - `LANE_OF = {"animate": "quick", "study": "study"}`, `LANES = ("main", "quick", "study")`; thread name `srmweb-jobs-study`. `JobOut.lane: Literal["main", "quick", "study"]`.
  - `STEPS["study"] = ("queued", "designs", "rating", "saved")`.
  - `class StudyRequest(BaseModel)`: `study_id: str` (`extra="forbid"`). `KINDS["study"] = (StudyRequest, run_study_job)`.
  - `run_study_job(req: StudyRequest, reporter: Reporter, ctx: JobContext) -> dict`: loads the study (spec None → `ValueError("an imported study without a spec cannot run")`), `check_cache_dir(ctx.settings.study_cache_path())`, `lock_folder(dir)`, `repair_tail`, then `run_all(..., cache_dir=study cache, workers=ctx.settings.workers, stop=reporter.cancelled, on_line=..., on_current=...)`. Returns `{"study_id": ..., "finished": True}`; `{"cancelled": True}` when stopped. A low disk raises `ValueError` with today's "stopped: N GB free on DIR, below 60 GB; free space and run again to resume" text (the job ends `failed`, resumable).
  - Progress fields: `step` (`"designs"` for search lines, `"rating"` while a finalist is rated), `designs_done` (design lines so far), `designs_total` (`len(run_keys) * shortlist`), `rated_done`, `rated_total` (`len(ratios) * len(coolings) * finalists`), `run_key` (`{"ratio", "cooling", "seed"}`), `current_design` (dict or None), `points_done`/`points_total` from `on_current`, `eta_s`.
  - `Reporter.snapshot` returns `self._fields["eta_s"]` when the job set that field, else today's `_eta`.
  - `study_eta(own: list[float], earlier: list[float], designs_left: int, rating_s: float, finalists_left: int) -> float | None` (module function): mean of `own` when `len(own) >= 3`, else mean of `earlier` (from `recent_design_seconds(preset, 20)`) when not empty, else None; result = mean × designs_left + rating_s × finalists_left. `rating_s` = mean of `recent_rating_times(preset)` or `RATING_BUDGET_S[preset]`.
- The runner's restart rule is unchanged: a running study becomes `interrupted` and is not requeued (B7).

- [ ] **Step 1: Write the failing tests**

```python
def test_study_and_evaluate_run_together_second_study_queues(make):
    gate = threading.Event()
    def run_fn(kind, req, rep, ctx):
        gate.wait(5); return {}
    store, runner = make(run_fn)
    s1, s2 = runner.submit("study", {"study_id": "a"}), runner.submit("study", {"study_id": "b"})
    ev = runner.submit("evaluate", {"case_id": "c"})
    _wait(store, s1, ("running",)); _wait(store, ev, ("running",))
    assert store.get_job(s2)["status"] == "queued" and runner.queue_position(s2) == 1
    gate.set()

def test_study_eta_rules():
    assert study_eta([10, 20, 30], [99], 4, 100, 1) == 20 * 4 + 100
    assert study_eta([10], [50, 70], 2, 0, 0) == 120
    assert study_eta([], [], 2, 100, 1) is None
```

In `tests/web/test_web_study_job.py` (fake engine: monkeypatch `srmapp.study.run_search`/`evaluate_design` as in Task 1's `fake_search`, and `srmapp.study.VOLATILE_ROOT` to a path outside `tmp_path`):

```python
def test_study_job_writes_lines_and_progress(tmp_path, fake_search): ...
    # result {"finished": True}; search.jsonl has design and run lines; final progress has designs_done > 0, run_key set

def test_study_job_uses_study_cache(tmp_path, fake_search):
    # the cache_dir seen by the fake run_search equals settings.study_cache_path(), never settings.cache_dir

def test_study_job_repairs_tail_and_resumes(tmp_path, fake_search):
    # run once with stop after 1 design -> {"cancelled": True}; append b'{"kind": "des' to search.jsonl;
    # run again -> finished, the torn text is gone, no design id appears twice

def test_study_job_low_disk_fails_with_message(tmp_path, fake_search, monkeypatch):
    monkeypatch.setattr("srmapp.study.disk_low", lambda d: 10 * 2**30)
    with pytest.raises(ValueError, match="below 60 GB"): run_study_job(...)

def test_study_job_refuses_changed_hash(tmp_path, fake_search):
    with pytest.raises(RunHashMismatch): ...   # lines written with another spec
```

- [ ] **Step 2: Run** `python -m pytest tests/web/test_web_jobs.py tests/web/test_web_study_job.py -v` — Expected: FAIL.
- [ ] **Step 3: Implement** as in the Interfaces block. Update the module docstring lane list.
- [ ] **Step 4: Run** `python -m pytest tests/web -m "not slow" -q` — Expected: PASS.
- [ ] **Step 5: Commit** `feat(srmweb): study job kind on its own lane, with design progress and ETA`

---

### Task 6: Study routes, SSE and the study cache on the settings page API

**Files:**
- Modify: `src/srmweb/api.py`, `src/srmweb/schemas.py`, `src/srmweb/results.py`, `web/openapi.json`, `web/src/api/schema.ts` (regenerated)
- Create: `tests/web/test_web_studies.py`

**Interfaces:**
- Consumes: Tasks 1 to 5; `srmapp.study.design_key` (below), `winners`, `format_report`, `finalist_inputs`, `read_lines`; `srmapp.bike_search.BikeSpec`; `srmapp.case.setup_document`; `srmweb.geometry.outline_svg`; `srmcore.topology.dxf_io.write_dxf`.
- Produces:
  - `srmapp.study.design_key(line: dict) -> str` = `f"{ratio:g}-{cooling}-{seed}-{id}"` (B8). Routes look a design up by comparing keys; they never parse one. A rated line wins over the design line with the same key.
  - Bodies (`schemas.py`): `StudyIn = StudySpec` (the route body), `StudyCreated {study_id, job_id}`, `StudyRequest` (Task 5).
  - Responses (`results.py`): `DesignLineOut` (`n: int` file line number from 1, `key: str`, and every `design_line` field as optional, so an old line without the stage-1 fields reads as null); `WinnerOut {ratio, cooling, winner: str | None, finalists: list[{key, rank}], pending: bool, notes: list[str]}`; `StudySummaryOut {id, name, origin, status, created, designs, feasible, rated, job_id}`; `StudyOut` = summary plus `spec: StudySpec | None`, `job: JobOut | None`, `winners: list[WinnerOut]`, `report: str` (`format_report(winners(lines, finalists))`, printed by the CLI), `provenance: dict | None` (Task 7). Status: the job's status; `"done"` for an import.
  - Routes, all under `/api` with cookie auth:
    - `POST /studies` (201, `StudyCreated`): body `StudyIn`; 422 with field paths on a bad spec (FastAPI's), 422 when `check_cache_dir(study_cache_path())` fails; creates record and folder, submits `study`, `set_study_job`.
    - `GET /studies` → `list[StudySummaryOut]`; `GET /studies/{id}` → `StudyOut`; 404 for an unknown id everywhere.
    - `GET /studies/{id}/designs?after=N` → `list[DesignLineOut]`, design and rated lines with `n > N` (`after` default 0).
    - `GET /studies/{id}/events?after=N`: SSE. `event: design` with `DesignLineOut` JSON for each new design or rated line (`n > after`, in order); `event: progress` with `JobOut`, sent on change as `/jobs/{id}/events` does (same keep-alive and poll constants); `event: end` with `JobOut` (or `{}` for an import) once the job is final and every line was sent.
    - `POST /studies/{id}/resume` (201, `StudyCreated`): 409 while a job is active; 409 for `origin == "import"` or `spec` None; 409 with the `check_run_hashes` message when it is not None (the web shows "Copy as new study").
    - `POST /studies/{id}/cancel` (202): cancels the active job; 409 when none is active.
    - `DELETE /studies/{id}` (204): 409 while a job is queued or running.
    - `GET /studies/{id}/designs/{key}/outline.svg`: `image/svg+xml`, one `<svg viewBox=...>` with the stator, rotor and shaft paths of `outline_svg(machine)` (`fill-rule="evenodd"`, neutral grey fills, no blue); 422 on an `InputError`.
    - `GET /studies/{id}/designs/{key}/setup`: `setup_document(finalist_inputs(spec, line))` as an attachment `<key>.srm-setup.json`; 409 when `spec` is None.
    - `GET /studies/{id}/designs/{key}/dxf`: `write_dxf(machine)` as `<key>.dxf`.
    - `POST /studies/{id}/designs/{key}/case` (201, `CaseOut`): stale draft case, origin `"study"`, label `f"{name} · {key}"`, inputs `finalist_inputs(...)`; 409 when `spec` is None.
    - `GET /studies/presets/bike` → `StudyPresetOut {spec: StudySpec, stack_target: float, design_seconds: float | None, rating_seconds: float}`: `BikeSpec` from `examples/bike_search.json` (path `Path(srmweb.__file__).parents[2] / "examples"`), `to_study(f"bike {date}")`; `stack_target` is `SearchSettings(**settings, stack_solve=True).stack_target` with no override; `design_seconds` the mean of `recent_design_seconds(preset)` (None when empty); `rating_seconds` as in Task 5.
    - `GET /settings/cache` gains `study: {path, files, bytes}` for `study_cache_path()`; `DELETE /settings/study-cache` (204) clears it, 409 while the `study` lane is busy. The existing `DELETE /settings/cache` never touches the study cache.

- [ ] **Step 1: Write the failing tests** (app from `create_app` with a `runner_factory` whose `run_fn` writes canned lines into the study folder; reuse the client helpers of `tests/web/test_web_api.py`)

```python
def test_create_list_get_study(client): # 201 {study_id, job_id}; list has it; GET has spec, job, report str
def test_bad_spec_gives_field_paths(client):
    r = client.post("/api/studies", json={**SPEC, "seeds": []})
    assert r.status_code == 422 and ["body", "seeds"] == r.json()["detail"][0]["loc"][:2]
def test_designs_after(client, study_with_lines):
    all_ = client.get(f"/api/studies/{sid}/designs").json()
    assert [d["n"] for d in client.get(f"/api/studies/{sid}/designs?after={all_[0]['n']}").json()] == [d["n"] for d in all_[1:]]
def test_design_line_out_accepts_old_line(client, study_with_lines):   # a line without torque_nm/binding
    assert client.get(...).json()[0]["torque_nm"] is None
def test_designs_route_ignores_torn_tail(client, study_with_lines):    # append b'{"kind": "de' -> 200, same lines
def test_events_send_designs_then_end(client, finished_study): # event order: design..., end
def test_events_after_resends_nothing_seen(client, running_study):
    # read 2 design events, reconnect with after=<last n>, the next event's n is last n + 1 (no duplicate, no gap)
def test_resume_cancel_delete(client, study): # resume 409 while active; cancel 202; delete 409 while active, 204 after; folder gone; study cache untouched
def test_resume_refuses_changed_hash(client, study_with_lines): # lines with another run_hash -> 409, detail has "run_hash"
def test_two_coolings_give_two_keys(client, study_two_coolings): # same candidate id, keys differ, both outline.svg 200
def test_outline_setup_dxf_case(client, study_with_lines): # svg content type, no "blue"; setup schema "srm-setup"; dxf starts with "0\nSECTION"; case origin "study", stale True
def test_bike_preset(client): # spec.speed.ratios == [8, 12, 15]; stack_target == approx(1.232)
def test_study_cache_size_and_clear(client): # GET /settings/cache has "study"; DELETE /settings/study-cache 409 while study lane busy
```

- [ ] **Step 2: Run** `python -m pytest tests/web/test_web_studies.py -v` — Expected: FAIL (404s).
- [ ] **Step 3: Implement** the routes and models. Read lines with `read_lines` (it drops a torn tail).
- [ ] **Step 4: Regenerate the API types**

Run: `python -m srmweb.openapi web/openapi.json; cd web; npm run gen:api; npx tsc -b --noEmit`
Expected: `schema.ts` has `StudyOut`, `DesignLineOut`, `StudyPresetOut`; type check passes.

- [ ] **Step 5: Run** `python -m pytest tests/web -m "not slow" -q` — Expected: PASS.
- [ ] **Step 6: Commit** `feat(srmweb): study routes, design lines, SSE events, exports and the bike preset`

---

### Task 7: Import of a run folder (`runs/bike-full`)

**Files:**
- Modify: `src/srmweb/api.py`, `src/srmweb/schemas.py`, `src/srmapp/study.py` (`import_check`)
- Test: `tests/web/test_web_studies.py`; fixture folder `tests/web/fixtures/study_import/search.jsonl` (6 lines: 4 design, 1 run, 1 rated, two run keys, made from the fake engine and committed)

**Interfaces:**
- Produces:
  - `srmapp.study.import_check(lines: list[dict]) -> dict`: raises `ValueError` naming the line number when a line lacks `kind`, `ratio`, `cooling`, `seed` or `run_hash`, when one run key carries two `run_hash` values, or when the design and rated lines carry more than one `srmapp_version` or `srmcore_version`. Returns `{"run_hashes": {"<ratio:g>-<cooling>-<seed>": hash}, "srmapp_version": ..., "srmcore_version": ...}` (B19: checked and stored, never recomputed).
  - `StudyImportIn {path: str, name: str, spec: StudySpec | None = None}`. With `spec`, every line's (ratio, cooling, seed) must be one of `run_keys(spec)` (422 otherwise); without it the record's spec is null.
  - `POST /studies/import` (201, `StudyCreated` with `job_id` null): 403 unless the request comes from the server's own machine: `request.client.host` is loopback or equals `settings.host` (the service binds the Tailscale address, see Open questions). 422 when the path has no `search.jsonl`, a line fails `read_lines` or `import_check`. Copies `search.jsonl` and `setups/` (not `lock`, not `strokes-before.json`, never a cache) into the new study folder and writes `provenance.json` with the `import_check` result; `StudyOut.provenance` reads it.

- [ ] **Step 1: Write the failing tests**

```python
def test_import_fixture_folder(client, local):   # local: TestClient whose client host is 127.0.0.1
    r = client.post("/api/studies/import", json={"path": str(FIXTURE), "name": "bike full", "spec": BIKE_SPEC})
    assert r.status_code == 201
    s = client.get(f"/api/studies/{r.json()['study_id']}").json()
    assert s["origin"] == "import" and s["status"] == "done" and len(s["provenance"]["run_hashes"]) == 2
    assert len(client.get(f"/api/studies/{s['id']}/designs").json()) == 5

def test_import_broken_line_is_422(client, tmp_path):   # copy of the fixture with line 3 cut to '{"kind'
def test_import_two_hashes_one_key_is_422(client, tmp_path):
def test_import_refused_off_machine(remote_client):      # client host 10.0.0.9, server host 127.0.0.1 -> 403
def test_null_spec_routes_refuse_cleanly(client):        # import without spec
    for path in ("setup", "case"): assert status in (409,) for GET setup / POST case
    assert resume -> 409; outline.svg -> 200; dxf -> 200
```

- [ ] **Step 2: Run** `python -m pytest tests/web/test_web_studies.py -k import -v` — Expected: FAIL.
- [ ] **Step 3: Implement** as above; regenerate the OpenAPI types as in Task 6 Step 4.
- [ ] **Step 4: Run** `python -m pytest tests/web -m "not slow" -q` — Expected: PASS.
- [ ] **Step 5: Commit** `feat(srmweb): import a bike search folder as a study`

---

### Task 8: `bike_search` becomes a client of the web API

**Files:**
- Modify: `src/srmapp/bike_search.py` (drop `_run`, `_report`, the export path and the signal handling; add the client)
- Create: `tests/app/test_app_bike_client.py`
- Modify: `tests/app/test_app_bike_search.py` (delete the tests of the removed direct-run CLI: the `main(["run", ...])`, `main(["report", ...])` and `main(["export", ...])` tests at lines 233, 238, 250, 367, 505, 624, 751; their engine behaviour stays covered by the `run_all`/`export_setups` tests)

**Interfaces:**
- Produces (in `srmapp.bike_search`):
  - `DEFAULT_URL`: `SRMWEB_URL` from the environment, else `http://{SRMWEB_HOST or 127.0.0.1}:{SRMWEB_PORT or 8000}`. `TOKEN_FILE = Path.home() / ".srmweb_token"`.
  - `class Client`: `__init__(self, url: str, token_file: Path = TOKEN_FILE)` (an `http.cookiejar.CookieJar` opener; `POST /api/login` with the stripped file text when the file exists); `get(path) -> object`, `post(path, body) -> object`, `download(path) -> bytes`, `events(path) -> Iterator[tuple[str, dict]]` (reads `event:`/`data:` pairs from the open response line by line). An HTTP error raises `SystemExit` with the status and the `detail`.
  - Subcommands: `run SPEC [--url URL] [--name NAME]` (BikeSpec file → `to_study(name or SPEC stem)` → `POST /api/studies`; prints the study id, then follows `/api/studies/{id}/events` and prints one line per `design` event in today's text `f"ratio {r:g} {cooling} seed {seed}: {id} {status} feasible={feasible} {seconds:.0f} s"` and rated lines as `f"ratio {r:g} {cooling}: rated {id} rank {rank} {status} feasible={feasible}"`; exits 0 on `end`; Ctrl-C prints `"stopped following; the study keeps running"` and exits 0); `report STUDY_ID [--url]` (prints `StudyOut.report`); `export STUDY_ID OUT_DIR [--url]` (for each `winners` entry downloads each finalist's setup to `r{ratio:g}-{cooling}-{rank}-{id}.srm-setup.json` and the winner's to `r{ratio:g}-{cooling}-winner.srm-setup.json`); `import PATH NAME [--spec SPEC] [--url]` (`POST /api/studies/import`; with `--spec` the BikeSpec file is converted and sent).
- No direct-run path remains (spec anti-goal).

- [ ] **Step 1: Write the failing tests** — a uvicorn server on a free port in a daemon thread (`uvicorn.Server(uvicorn.Config(app, port=port)).run` with `server.should_exit = True` on teardown), app from `create_app` with `SRMWEB_TOKEN="t"`, the Task 1 fake engine patched into `srmapp.study`, and `srmapp.study.VOLATILE_ROOT` patched.

```python
def test_client_logs_in_from_token_file(server, tmp_path):
    (tmp_path / "tok").write_text("t\n")
    assert Client(server.url, tmp_path / "tok").get("/api/studies") == []
    with pytest.raises(SystemExit, match="401"):
        Client(server.url, tmp_path / "none").get("/api/studies")

def test_run_report_export(server, tmp_path, capsys):
    main(["run", str(SMOKE_SPEC), "--url", server.url])
    out = capsys.readouterr().out
    assert "feasible=" in out and "rated" in out
    sid = out.splitlines()[0].split()[-1]
    main(["report", sid, "--url", server.url]);  assert "winner" in capsys.readouterr().out
    main(["export", sid, str(tmp_path / "x"), "--url", server.url])
    assert any(p.name.endswith("-winner.srm-setup.json") for p in (tmp_path / "x").iterdir())

def test_import_subcommand(server, tmp_path): # fixture folder of Task 7 -> prints a study id; GET shows origin import
```

(The token file is passed through a monkeypatched `TOKEN_FILE` for `main`.)

- [ ] **Step 2: Run** `python -m pytest tests/app/test_app_bike_client.py -v` — Expected: FAIL.
- [ ] **Step 3: Implement** the client and subcommands; remove the direct-run code.
- [ ] **Step 4: Run** `python -m pytest tests/app -m "not slow" -q -k "bike or study or layering"` — Expected: PASS; `test_app_layering` confirms `srmapp` does not import `srmweb` (the test file may).
- [ ] **Step 5: Commit** `feat(srmapp): bike_search runs, reports, exports and imports through the web API`

---

### Task 9: Web: study library, Generate page and navigation

Load the `shadcn` and `modern-web-guidance` skills first (Global Constraints).

**Files:**
- Create: `web/src/lib/study.ts`, `web/src/lib/study.test.ts`, `web/src/api/studies.ts`, `web/src/api/useStudyEvents.ts`, `web/src/pages/GeneratePage.tsx`, `web/src/components/generate/StudyForm.tsx`, `web/src/components/generate/MarginSlider.tsx`, `web/src/components/generate/StudyForm.test.tsx`
- Modify: `web/src/App.tsx` (routes `/generate`, `/studies`, `/studies/:id`; `/` redirects to `/generate`; `/search` stays), `web/src/components/layout/AppShell.tsx` (`{ label: "Generate", to: "/generate", icon: Sparkles }` first), `web/src/lib/steps.ts` (`study` labels: Queued, Designs, Rating finalists, Saved; a `designs` detail "`d` / `t` designs · rated `r` / `R`"), `web/src/components/run/QueuePanel.tsx` (`LANE_LABEL.study = "study lane"`, lane order main, study, quick)
- Add with the CLI: `npx shadcn@latest add slider checkbox toggle-group field radio-group`

**Interfaces:**
- Consumes: `schema.ts` types `StudySpec`, `StudyOut`, `StudySummaryOut`, `DesignLineOut`, `StudyPresetOut`, `StudyCreated`, `JobOut`.
- Produces:
  - `lib/study.ts`: `type Line = DesignLineOut`; `cardNumbers(l: Line): { od_mm, stack_mm, mass_kg, torque_nm, power_kw, ripple, rated: string }` (each a display string, `"–"` for null; `rated` is `"0.91/1.58"` or `"unrated"`); `bindingText(l: Line): string` (feasible → `"binds: <binding>"`, infeasible → the binding text, null → `"–"`); `type Filters = { feasible: boolean; rated: boolean; poleSet: string | "all"; ratio: number | "all"; ranges: Record<Goal, [number, number] | null> }`; `applyFilters(lines: Line[], f: Filters): Line[]`; `type SortKey = "mass" | "torque" | "power" | "rated_peak"`, `sortLines(lines, key, asc): Line[]` (nulls last); `GOALS = ["mass", "torque", "power", "ripple"] as const`, `goalValue(l, g): number | null` (ripple is null in stage 1); `latestByKey(lines): Line[]` (a rated line replaces its design line); `estimateText(runs: number, shortlist: number, designSeconds: number | null, finalists: number, ratingSeconds: number): string` (`"72 runs of up to 12 designs, about 9 nights"`; one night = 8 h; no design time → `"no estimate yet"`); `marginWarning(margin: number, stackTarget: number): string | null` (below → `"below 1.232 the 12 % loss-torque allowance is not covered"`, with the target formatted to 3 decimals).
  - `api/studies.ts`: `useBikePreset()`, `useStudies()`, `useStudy(id)`, `createStudy(spec)`, `resumeStudy(id)`, `cancelStudy(id)`, `deleteStudy(id)`, `openAsCase(id, key)` (TanStack Query, `api()` from `client.ts`).
  - `api/useStudyEvents.ts`: `useStudyEvents(id: string): { lines: Line[]; job: JobOut | null; connected: boolean }`. Loads `GET designs` first, then opens `EventSource(/api/studies/{id}/events?after=<last n>)`; on error it closes, waits 2 s and reopens with the last `n` it holds; `design` appends (skip `n` already held), `progress` sets job, `end` closes.
  - `StudyForm`: fields of the sketch in spec section 6.1 (Preset select with "Bike"; Name; Load: peak power kW, continuous kW, bus V, max bus V, phase current A; Box: OD mm, total length mm, pole sets as checkboxes over 6/4, 8/6, 12/8, 16/12, material select from `/api/materials`; Speed: RadioGroup one speed (base, top r/min) or ratio sweep (wheel r/min, base/top share, ratios as comma text); Cooling: jacket checkbox, end spray disabled with "refused: no oil data"; Margin; Budget: designs per run, seeds, shortlist, per pole set, preset `screening`/`full`, rate top). Inputs show kW, mm and r/min; the body is SI (`lib/units.ts`). The margin is sent as null when it equals the preset's `stack_target` to 3 decimals. A 422 shows each message under its field by `loc` (as `lib/caseForm.ts` does). "Import setup" reads a local JSON file: a bike spec (has `wheel_rpm`) or a study spec, into the form. Generate posts and navigates to `/studies/:id`.
  - `MarginSlider`: shadcn Slider, 1.00 to 1.30, step 0.01, keyboard steps of 0.01, value shown to 3 decimals, the warning below it.

- [ ] **Step 1: Write the failing tests** (`study.test.ts`, `StudyForm.test.tsx`)

```ts
test("old line shows dashes", () => {
  const n = cardNumbers({ n: 1, key: "8-jacket-0-c1", kind: "design", feasible: true, mass_kg: 19.1 } as Line)
  expect([n.torque_nm, n.power_kw, n.ripple]).toEqual(["–", "–", "–"])
  expect(n.rated).toBe("unrated")
})
test("binding text", () => {
  expect(bindingText({ feasible: true, binding: "power" } as Line)).toBe("binds: power")
  expect(bindingText({ feasible: false, binding: "no stroke at 19890 r/min" } as Line)).toBe("no stroke at 19890 r/min")
})
test("filters and sort", () => { /* feasible-only drops infeasible; ratio filter; nulls sort last both ways */ })
test("rated line replaces its design line", () => { expect(latestByKey([d, r]).map((l) => l.kind)).toEqual(["rated"]) })
test("estimate text", () => { expect(estimateText(72, 12, 768, 15, 9334)).toMatch(/^72 runs of up to 12 designs, about \d+ nights$/) })
test("margin warning", () => { expect(marginWarning(1.20, 1.232)).toMatch(/1\.232/); expect(marginWarning(1.232, 1.232)).toBeNull() })
```

`StudyForm.test.tsx`: the Bike preset fills peak power 30 kW and ratios "8, 12, 15"; moving the slider below 1.232 shows the warning; a 422 with `loc ["body", "seeds"]` shows under Seeds; the margin is sent as null at the preset value (mock `fetch`).

- [ ] **Step 2: Run** `cd web; npx vitest run src/lib/study.test.ts src/components/generate` — Expected: FAIL.
- [ ] **Step 3: Implement** the library, hooks, form, page, routes and nav.
- [ ] **Step 4: Run** `cd web; npx vitest run; npm run build` — Expected: all PASS (including `noBlue.test.ts`, `steps.test.ts`, `QueuePanel.test.tsx`); build OK.
- [ ] **Step 5: Commit** `feat(web): Generate page with the study form and margin slider`

---

### Task 10: Web: study page gallery, studies list, settings, versions

Load the `shadcn` and `modern-web-guidance` skills first.

**Files:**
- Create: `web/src/pages/StudyPage.tsx`, `web/src/pages/StudiesPage.tsx`, `web/src/components/generate/{ProgressStrip,DesignCard,GalleryPlots,CompareTable,DesignSheet}.tsx`, `web/src/components/generate/{DesignCard,ProgressStrip}.test.tsx`
- Modify: `web/src/pages/SettingsPage.tsx` (study cache size and its own Clear button), versions: `src/srmapp/__init__.py` 0.19.0, `src/srmweb/__init__.py` 0.13.0, `web/package.json` (and lock) 0.13.0; regenerate `schema.ts` if the version shows in it.

**Interfaces:**
- Consumes: Task 9 `lib/study.ts`, `api/studies.ts`, `useStudyEvents`; `MotorDiagram` (`components/candidate/MotorDiagram.tsx`, `{ machine }`); `PlotlyPlot` with `plotTheme`; `INFERNO_SCALE`.
- Produces:
  - `ProgressStrip({ job, studyName })`: status, run key ("ratio 12 · jacket · seed 1"), "designs d/t · rated r/R", a Progress bar on designs, ETA from `job.progress.eta_s` (`fmtAbout`), and "now mapping:" with `MotorDiagram` of `progress.current_design.machine` (a still outline; no animation under `prefers-reduced-motion`). Buttons: Cancel while active; Resume when the job is interrupted, cancelled or failed; on a 409 whose detail names `run_hash`, a "Copy as new study" button that posts the same spec with " (copy)" added to the name.
  - `DesignCard({ line, selected, onSelect, onOpen })`: `<img loading="lazy" src=outline.svg alt="<pole set> lamination">`, pole set × ratio, "OD×stack mm", mass, torque, power, ripple, rated or "unrated", a feasibility chip (Badge), `bindingText`, a compare Checkbox with an accessible label. New cards fade in (none under `prefers-reduced-motion`).
  - `GalleryPlots({ lines, x, y, colour, mode, onBrush })`: scatter (feasible filled `circle`, infeasible `circle-open`, colour on `INFERNO_SCALE`) or `parcoords` over the goals that have at least one finite value; parcoords `constraintrange` changes call `onBrush(ranges)`, which feeds `Filters.ranges`. Under it, the one-line note: "Close designs compare better than absolute values: EM is 15 to 19 % off measured motors, above the 10 to 15 % target."
  - `CompareTable({ lines })`: up to 6 selected, one column each, rows = the card numbers plus binding.
  - `DesignSheet({ line, open, onOpenChange })`: shadcn Sheet with SheetTitle = key; notes (`error`), failed and not-run limits, loss points table, winding.
  - `StudyPage`: strip, filters (feasible, rated, pole set, ratio), sort, plot axis selects and scatter/parallel ToggleGroup, plots, card grid (`latestByKey` then filters and sort), selection bar: Compare (opens CompareTable in a Dialog), Open as cases (one `openAsCase` per selected, then navigate to `/cases`), Export setup and Export DXF (enabled with exactly one selected; download via `apiBlob`). Setup, Open as cases are disabled with a tooltip when the study has no spec.
  - `StudiesPage`: table of name, status, origin, designs, feasible, rated, created; row links to `/studies/:id`; Delete with a confirm Dialog (409 shown as a toast).
- Checked at desktop width and at 375 px (spec 6.5).

- [ ] **Step 1: Write the failing tests**

```tsx
test("card shows dashes and unrated for an old line", () => {
  render(<DesignCard line={OLD_LINE} selected={false} onSelect={() => {}} onOpen={() => {}} />)
  expect(screen.getAllByText("–").length).toBeGreaterThanOrEqual(3)
  expect(screen.getByText("unrated")).toBeInTheDocument()
  expect(screen.getByRole("checkbox", { name: /compare/i })).toBeInTheDocument()
})
test("card shows rated numbers and binding", () => { /* "0.91/1.58", "binds: power", chip "feasible" */ })
test("strip shows run key, counts and ETA", () => { /* job.progress {run_key, designs_done 7, designs_total 12, rated 0/5, eta_s 11400} -> "ratio 12 · jacket · seed 1", "7/12", "about 190 min" */ })
test("strip offers resume for an interrupted study", () => { /* status interrupted -> button "Resume" */ })
```

- [ ] **Step 2: Run** `cd web; npx vitest run src/components/generate` — Expected: FAIL.
- [ ] **Step 3: Implement** the components, pages, settings change and version bumps.
- [ ] **Step 4: Run** `cd web; npx vitest run; npm run build`, then `python -m pytest -m "not slow" -q` — Expected: all PASS.
- [ ] **Step 5: Browser check:** `srmweb` on a test port with a copy of the Task 7 fixture imported; open `/generate`, `/studies`, `/studies/:id` at desktop width and at 375 px; check the gallery, plots, sheet, compare and both exports render without console errors. Record what was checked for the step report.
- [ ] **Step 6: Commit** `feat(web): study gallery with plots, compare, exports and the studies list; srmapp 0.19.0, srmweb and web 0.13.0`

---

### Task 11: Real smoke study on the LattePanda (manual, before merge)

No code. Runs on the branch, deployed to `srm-web.service` (the owner's always-on web app), so the owner sees progress. Start only after `bike-full` has finished: the LattePanda has 30 GB, `bike-full` may use up to 24 GB, and a study plus an Evaluate beside it would not fit.

- [ ] **Step 0:** Copy `srmweb.db` to `srmweb.db.v3-backup` and record its path in the Tracker row. The branch migrates the store to v4, and main's v3 code refuses a v4 file, so this copy is the only way back if the branch is dropped.
- [ ] **Step 1:** Restart `srm-web.service` on the branch build (`cd web; npm run build` first). Check `GET /api/health` and that `/generate` loads at `http://100.95.108.15:8000`.
- [ ] **Step 2: Import** `runs/bike-full` (only after its log shows the last ratio done): `python -m srmapp.bike_search import runs/bike-full "bike full 2026-12-05" --spec examples/bike_search.json`. Expected: a study id; the gallery shows every line's card (79 on 2026-12-07, more if it ran on), with "–" for torque, power and binding (B10).
- [ ] **Step 3: Smoke study from the Generate page:** load the Bike preset, change it to `examples/bike_search_smoke.json`'s values (or Import setup with that file), press Generate. While it maps its first design, start an Evaluate of an existing case from the web. Record the peak memory of the service cgroup: `cat /sys/fs/cgroup/user.slice/user-$(id -u).slice/user@$(id -u).service/app.slice/srm-web.service/memory.peak` (reset it before with `echo 0 >` the same file if the kernel allows; otherwise record the value before and after).
- [ ] **Step 4: Smoke study from the CLI:** `python -m srmapp.bike_search run examples/bike_search_smoke.json --name "smoke cli"`; it queues behind the first study. Check `report` and `export` against it once it ends.
- [ ] **Step 5:** Check that the web cache (`SRMWEB_CACHE_DIR`) lost no stroke files during the study (count before and after) and that `<cache>-studies` was used.
- [ ] **Step 6:** Write the numbers (design times, memory peak of the pair, both ETAs against the real time) into the PR description and the Tracker row's Status note. They go into the step report in Task 12.

---

### Task 12: Docs, step report, project doc and tracker (after merge)

Do this in the session that merges, after CI is green on main. Follow `docs/writing-plan.md`.

**Files:**
- Modify: `docs/bike-search.md` (rewrite: the study runs in the web app; the CLI is a client (`run`, `report`, `export`, `import`, `--url`, `SRMWEB_URL`, `~/.srmweb_token`); `SRMWEB_STUDY_DIR`, `SRMWEB_STUDY_CACHE`; the separate bike-search systemd service line goes away because `srm-web.service` now runs studies), `CLAUDE.md` (srmapp paragraph: `srmapp.study`, `stack_target_override`, design-line fields, binding rule, srmapp 0.19.0; Web layer: `study` lane and job kind, study routes, store schema v4, env vars, Generate pages, srmweb and `web/` 0.13.0; the command list entry for `bike_search`), `docs/reports/README.md` (new row)
- Create: `docs/reports/generate-1.md` from `docs/reports/TEMPLATE.md` (spec section 6.8 names `generate-1.md`; see Open questions)

- [ ] **Step 1:** Write the report: Goal (spec 6.8), What shipped (one line per part), Results (smoke design times, memory peak of study plus Evaluate, import line count, CI run), Decisions (B1 to B10, B19 and the calls this plan made, listed in Open questions below), Open after this step (stage 2), Evidence.
- [ ] **Step 2:** Update `docs/bike-search.md`, `CLAUDE.md`, `docs/reports/README.md`. Markdown-only, so it goes straight to main.
- [ ] **Step 3:** Notion: project doc "SRM design tool — how it was built" (fetch first; Generate stage 1 section and a dated row in the milestone table), the Tracker rows touched (Done only when every "Done when" of spec 6.8 holds) and the progress page lead and Owner summary (plain names, at most 5 lines, accuracy against the 10 to 15 % target).
- [ ] **Step 4: Commit** `docs: Generate stage 1 report, bike search guide and CLAUDE.md`

---

## Open questions and calls this plan made

Controller rulings (2026-12-07, after the plan check):
- Ruling: the import route accepts a request only from the server's own machine (`request.client.host` loopback or equal to `SRMWEB_HOST`). This settles the server-host item below, so the owner does not need to answer it. Why: it reads a server path, as the custom controller folder does, and that folder is loopback-only too. Cost if wrong: the owner cannot import from a phone. A later change can widen it.
- Ruling: no merge or code pull into the main checkout while `bike-full` runs (Global Constraints). Why: spawn workers import from that checkout. Cost if wrong: the merge waits up to about one day.
- Ruling: Task 11 runs after `bike-full` ends, and Step 0 backs up `srmweb.db` first. Why: memory (30 GB machine), and the v4 migration is one-way. Cost if wrong: the smoke check is a few hours later.

- Server host: `srm-web.service` binds `100.95.108.15`, so a server-host loopback check would refuse every import and a `127.0.0.1` CLI default cannot connect. This plan allows an import from the server's own machine (`request.client.host` loopback or equal to `SRMWEB_HOST`) and takes the CLI default URL from `SRMWEB_URL`/`SRMWEB_HOST`. Owner to confirm.
- `StudySpec.margin` is `None` by default (the formula value), not a fixed 1.232: the formula depends on the material grade, and None keeps default hashes equal for every material. The form shows the formula value from `GET /studies/presets/bike`.
- The spec's settings row says "the SETTING_KEYS plus margin"; `SearchSettings.margin` is the feasibility margin, so `margin` stays a top-level field only and never reaches `SearchSettings.margin`.
- `StudySpec` adds `pole_sets` and `materials` to the allowed settings (the form has them; `SETTING_KEYS` does not).
- One-speed studies use ratio `1.0` in run keys and design keys.
- Every study is loss-only with rated finalists; a non-loss-only `BikeSpec` does not convert.
- An import may carry a spec in the body (`runs/bike-full` uses `examples/bike_search.json`, spec 6.6); without it the spec is null. Lines alone cannot rebuild a spec. Provenance goes to `provenance.json` in the study folder, because the `studies` table has no column for it.
- An imported study cannot be resumed.
- Added routes not in the spec table: `GET /studies/presets/bike`, `DELETE /settings/study-cache`; added CLI subcommand `import`.
- Binding: "thermal headroom over 20 K" is read as `thermal_headroom_k / 20`. OD, length and mass over limit come after the spec's four infeasible branches.
- Report file name: spec 6.8 says `docs/reports/generate-1.md`; the request said `generate-stage-1.md`. This plan uses the spec's name.
