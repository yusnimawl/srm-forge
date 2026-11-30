# Rating memory fix Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A finalist rating of the full bike search holds a few GB, not 30 GB, with every rating number exactly unchanged, and an out-of-memory event during a finalist rating no longer loses that finalist.

**Architecture:** `ThermalContext.stroke` keeps only the loss results of a stroke. It drops the whole `StrokeFields` (B of stator, rotor and coil) after the loss is computed. In wire mode it first computes the skin and proximity loss of the stroke and keeps the two numbers in a new field `StrokeLoss.ac_parts`. `rate_finalists` treats a worker crash or a `MemoryError` as an interruption: it writes an `interrupted` line, not a permanent failed line, and rates the finalist again on resume, up to 3 attempts. A probe script measures the memory before and after.

**Tech Stack:** Python 3.12, numpy, pytest, systemd user units (cgroup v2).

**Spec:** `docs/research/rating-memory-and-workers.md` (the cause, the numbers, the recommended fix). Tracker row "Finalist rating needs 24 GB and 3 h: memory/worker policy and out-of-memory handling" (rank 11.91).

## Global Constraints

- srmapp 0.15.0 -> 0.15.1. srmcore, srmweb (0.12.4) and `web/` do not change: no API or response model changes.
- No change to `srmcore` (`maps/stroke.py` and the npz stroke cache stay as they are), so `ENGINE_REVISION` and the engine digest pin do not change.
- Every rating number stays bit-equal: the held stroke changes what is kept, never how a number is computed.
- No new test builds a map or solves a stroke. A test may build a mesh only through the existing `rig` fixture of `tests/app/test_thermal_load.py`.
- Work on branch `rating-memory` in a worktree (superpowers:using-git-worktrees). In a worktree, run every Python command with `PYTHONPATH=src` (the shared `.venv` imports the main checkout).
- Scripts that build maps or strokes have `if __name__ == "__main__":`.
- Caches go under `/home` (here `runs/`, which git ignores), never under `/tmp`. Do not commit `runs/` or a cache.
- Writing follows `docs/writing-plan.md` (no-ai-slop, STE-flavoured). Comments explain the code as it is now.
- No finalist worker pool and no pool over rating speeds in this plan.

## Decisions

1. **Drop the whole `fields`, not only the B arrays.** The research note counts 101 MB of B per stroke. The other per-stroke field arrays (centroids, areas, region and material name arrays, `coil_side`, `coil_areas`) add about 4.8 MB more (string arrays of 33 000 and 32 000 elements at 32 to 44 bytes each). The rating reads none of them. After `stroke_losses`, the rating reads `iron_w`, `sides[*].element_w` and, in wire mode only, `fields.angles`, `fields.stator.pitch`, `fields.b_coil`, `fields.coil_side` and `fields.coil_areas` for the AC copper loss. So the held stroke is `dataclasses.replace(sl, fields=None, ac_parts=...)`. It keeps the two `_Side` objects (about 0.53 MB: `he_mass` and `element_w`, 33 000 float64 each) and the small dicts. A later read of `held.fields` fails loudly (`AttributeError` on None); an empty array would fail silently.
2. **Wire mode: compute the AC copper loss at stroke time and keep the result.** `point_heat` calls `ac_copper_parts(self.hot, self.wire, phase, period, b_coil, coil_side, coil_areas, self.machine, self.limit)`. Every argument is fixed for one context and one stroke key (rpm, torque): the hot winding, the wire, the machine and the limit temperature belong to the context, and the period comes from the stroke's rpm. So the same function on the same inputs at stroke time gives the same two floats. Keeping `b_coil` in wire mode would hold 31 MB per stroke, about 9.3 GB for 300 strokes and 56 GB for the 1800-stroke bound: not safe under `MemoryHigh=20G`. Reading the npz back on demand costs a decompress per heat call and depends on the cache directory. Both are rejected.
3. **Readers of held strokes and of the B arrays (grep of `src/`, `examples/`, `tools/`):**

   | Reader | What it reads | Decision |
   |---|---|---|
   | `ThermalContext.shaft_top`, `covering_stroke`, `loss_at` (`srmapp/thermal.py`) | `s[0]` trace, `s[1].iron_w` | unchanged |
   | `ThermalContext._heat` -> `point_heat` (`srmapp/thermal_load.py`) | `sides[*].element_w`; wire mode the five field arrays | uses `ac_parts` when set (Task 3) |
   | `ThermalContext.stroke` warm list | `sl.fields.a` before the strip | unchanged, still read before the strip |
   | `rate_context` (`Rating.n_strokes`) | counts non-None entries | unchanged |
   | `_fields` and `fields_out` (`srmapp/thermal.py`), `GET /api/cases/{id}/thermal/fields`, the web Thermal tab | temperature fields of the thermal solves, `ctx.domain` | no stroke field read; unchanged |
   | `efficiency_map` (`srmapp/losses.py`) | its own `stroke_losses` result, `fields.b_coil` | not a held stroke; unchanged |
   | `b_waveform` (`srmapp/losses.py`), `GET .../losses/b` | the npz file in `<cache_dir>/strokes/` | cache unchanged; unchanged |
   | `examples/rating_timing.py` | keys of `self.strokes`, `s[0].torque_avg`, `s[1].iron_w` | unchanged |
   | `examples/rating_profile.py` | wraps `point_heat` by name | signature unchanged |
4. **Interruption rule in `rate_finalists`.** The statuses `WorkerCrashed`, `BrokenProcessPool` and `MemoryError` (as `Evaluation.status` from the batch boundary of `evaluate_stage2`, or as the name of an exception that reaches `rate_finalists`) are transient. When `stop()` is false, a transient result writes an `interrupted` line and the loop goes on to the next finalist. The finalist has no rated line, so the next `run` of the same command rates it again. After `MAX_RATING_ATTEMPTS` (3) transient results for one finalist, the third writes the failed rated line as today, with the error `"<status> in 3 attempts: <error>"`. Other failures stay permanent, as today. Reason: an OOM-killed worker gives `WorkerCrashed`, which today becomes a silent, permanent loss of a finalist. The cap stops a finalist that always crashes from blocking a run for ever. A kill of the main process writes no line at all; that case is covered by `OOMPolicy=stop` and the manual resume.
5. **Service policy.** `MemoryHigh=20G`, `MemoryMax=24G`, `MemorySwapMax=4G`, `OOMPolicy=stop`, `KillMode=mixed`, finalists one after another (the current loop). `OOMPolicy=stop` replaces `continue`: an OOM kill then stops the unit, the main process gets SIGTERM, `stop()` turns true and nothing is written for that finalist. The owner asked the builder to decide the OOM policy (the open "OOMPolicy input" in `docs/bike-search.md` closes with this decision).
6. **Parallelism.** Keep finalists sequential and `--workers` at its default. Do not build a finalist pool or a speed pool. The spawn cost of the 8-worker pool that each stroke cache miss starts (research note item 6) is not measured; it goes into the docs as an open item with a measuring method (Task 7). Reason: after the fix, the rating time is mostly the 60 field solves per miss and the single-threaded loss and thermal work; a finalist pool would compete with the stroke pools for the same 16 logical cores.
7. **Pass numbers for the probe.** Per held stroke after the fix: about 0.55 MB (the two `_Side` arrays plus the trace). 309 strokes give about 0.17 GB; the 1800-stroke bound gives about 1 GB. The base of the main process (interpreter, NGSolve, meshes, the maps, the warm list of at most 6 x 19 MB, the network cache, the transient arrays of one stroke load and its loss) is about 2 to 3 GB. Pass: peak RSS of the main process (`VmHWM`) below 4 GB for the whole evaluation of finalist `e09b86041e59`, and an RSS slope below 2 MB per stroke. Before the fix the slope is expected at 95 to 105 MB per stroke.
8. **End-to-end equality instead of a new mocked full rating.** `rate_context` needs real thermal networks, so a mocked full rating would test the mocks. The exact check is: (a) density mode, the probe's rated numbers for `e09b86041e59` equal the four kW/kg values of its rated line in `runs/bike-smoke-loss2/search.jsonl` exactly (the strokes come from the same npz files, so the B is the same bits); (b) wire mode, `examples/rating_timing.py` before and after on one cache directory, compared with `examples/rating_compare.py`, every difference 0.0. The fast tests pin the two pieces the equality rests on (Tasks 3 and 4).
9. **Where the results go.** The memory numbers go into `docs/r5-thermal-results.md` (a new section "Rating memory (srmapp 0.15.1)"), the probe records into `docs/validation/rating_memory_before.json` and `rating_memory_after.json`, the step report into `docs/reports/bike-v1-rating-memory.md`.

## Review Focus

1. A wire-mode rating after the fix: the AC parts must be computed with the context's hot winding, wire, machine, limit temperature and the stroke's rpm, the same arguments `_heat` passes. Test: `test_wire_mode_holds_the_ac_parts` (Task 4) asserts the arguments.
2. A stroke that comes from the npz cache (`fields.a` is None): it must be stripped too, and the warm list must not change. Test: `test_cached_stroke_is_stripped_and_not_held_warm` (Task 4).
3. A stroke with no trace (`min_copper_stroke` returns None): the held value stays None and nothing is stripped. Test: `test_no_trace_holds_none` (Task 4).
4. An `interrupted` line in `search.jsonl` read by `report`, `winners`, `export_setups` and a resumed `run_all`: none may fail on the new kind, and the group shows as pending. Test: `test_interrupted_line_leaves_report_and_export_working` (Task 5).
5. A transient failure while the run is stopping (SIGTERM from `OOMPolicy=stop`): no line is written, so the finalist is rated again. Test: `test_crash_while_stopping_writes_nothing` (Task 5).
6. The probe on a machine without cgroup v2 files or outside a scope: memory fields are None, the probe does not fail. Test: `test_sample_without_cgroup_files` (Task 1).

---

### Task 1: Memory probe script

**Files:**
- Create: `examples/rating_memory_probe.py`
- Test: `tests/app/test_rating_memory_probe.py`

**Interfaces:**
- Produces: the command `python examples/rating_memory_probe.py SETUP --cache-dir DIR [--every N] [--max-strokes N] [--workers N] [--json PATH]`; the pure helpers `memory_stat(text: str) -> dict[str, int]`, `cgroup_dir(proc_cgroup: str, root: Path = Path("/sys/fs/cgroup")) -> Path | None`, `sample(n_strokes: int, t0: float, cgroup: Path | None) -> dict`, `slope_mb(samples: list[dict], key: str = "rss_mb") -> float`.

- [ ] **Step 1: Create the worktree and branch** `rating-memory` from main (superpowers:using-git-worktrees), at `/home/server/srm-forge/.worktrees/rating-memory`.

- [ ] **Step 2: Write the failing tests** in `tests/app/test_rating_memory_probe.py`. Load the script with `importlib.util.spec_from_file_location` as `tests/app/test_rating_compare.py` does.

```python
def test_memory_stat_parses_key_value_lines():
    assert probe.memory_stat("anon 1048576\nfile 2097152\n") == {"anon": 1048576, "file": 2097152}

def test_cgroup_dir_from_proc_line(tmp_path):
    assert probe.cgroup_dir("0::/user.slice/x.scope\n", tmp_path) == tmp_path / "user.slice/x.scope"
    assert probe.cgroup_dir("1:name=systemd:/x\n", tmp_path) is None     # no cgroup v2 line

def test_slope_in_mb_per_stroke():
    assert probe.slope_mb([{"stroke": 0, "rss_mb": 100.0}, {"stroke": 10, "rss_mb": 1110.0}]) == pytest.approx(101.0)
    assert math.isnan(probe.slope_mb([{"stroke": 0, "rss_mb": 100.0}]))

def test_sample_without_cgroup_files(tmp_path):
    s = probe.sample(3, time.monotonic(), tmp_path / "missing")
    assert s["stroke"] == 3 and s["rss_mb"] > 0 and s["hwm_mb"] >= s["rss_mb"]
    assert all(s[k] is None for k in ("cg_current_mb", "cg_swap_mb", "cg_peak_mb", "anon_mb", "file_mb"))
```

- [ ] **Step 3: Run the tests to see them fail.** Run: `PYTHONPATH=src python -m pytest tests/app/test_rating_memory_probe.py -v`. Expected: FAIL (file not found).

- [ ] **Step 4: Write `examples/rating_memory_probe.py`.**
  - Docstring: purpose, usage, and the run line of Task 2 step 3.
  - `sample` reads `VmRSS` and `VmHWM` from `/proc/self/status` (kB to MB), and from `cgroup` the files `memory.current`, `memory.swap.current`, `memory.peak` and `memory.stat` (`anon`, `file`), bytes to MB; a missing file or a None `cgroup` gives None. Keys: `stroke`, `t_s`, `rss_mb`, `hwm_mb`, `cg_current_mb`, `cg_swap_mb`, `cg_peak_mb`, `anon_mb`, `file_mb`.
  - `slope_mb` is the least-squares slope (`np.polyfit(..., 1)[0]`) of `key` against `stroke`; NaN with fewer than 2 samples.
  - `main()`: read the setup with `srmweb.setup.SetupFile.model_validate_json` and `case_inputs_from_setup`. Wrap `srmapp.thermal.ThermalContext.stroke` as `examples/rating_timing.py` does, count the new keys, and take a `sample` every `--every` (default 5) new strokes; print each sample as one JSON line (flush). Call `evaluate_design(inputs, case_id=<setup file stem>, thermal=True, n_speeds=6, workers=args.workers, cache_dir=args.cache_dir, cancel=lambda: max_strokes is not None and count >= max_strokes)`. At the end take one more sample and write (stdout and `--json`): `setup`, `srmapp`, `every`, `max_strokes`, `n_strokes`, `samples`, `hwm_mb` (largest `hwm_mb`), `slope_mb`, `seconds`, `status`, `feasible`, `rated_continuous_kw_per_kg`, `rated_peak_kw_per_kg`, `nominal_continuous_kw_per_kg`, `nominal_peak_kw_per_kg` (from the `Evaluation`, NaN as None), `winding` (`turns`, `paths`, `current_a`, or None).
  - `if __name__ == "__main__": main()`.

- [ ] **Step 5: Run the tests.** Run: `PYTHONPATH=src python -m pytest tests/app/test_rating_memory_probe.py -v`. Expected: 4 passed.

- [ ] **Step 6: Commit.**

```bash
git add examples/rating_memory_probe.py tests/app/test_rating_memory_probe.py
git commit -m "examples: rating memory probe"
```

### Task 2: Before measurements (no code change)

**Files:**
- Create: `docs/validation/rating_memory_before.json`

**Interfaces:**
- Consumes: the probe of Task 1. Produces: the before record and `runs/rating-memory/timing_before.json` (not committed), used in Task 6.

- [ ] **Step 1: Make a detached worktree of the pre-fix code** at the Task 1 commit: `git worktree add --detach /home/server/srm-forge/.worktrees/rating-memory-before HEAD`. All before runs use it, so the edits of Tasks 3 to 5 cannot reach a running process (lazy imports and spawned workers read the files at run time).

- [ ] **Step 2: Check that the setup file rebuilds the finalist's inputs.** From the before worktree, with `PYTHONPATH=src`, run a one-line Python check: `setup_document(case_inputs_from_setup(SetupFile.model_validate_json(text)))` equals `json.loads(text)` for `/home/server/srm-forge/runs/bike-smoke-loss2/setups/r15-jacket-1-e09b86041e59.srm-setup.json`. Expected: True. If False, stop and report: the probe would not reproduce the recorded rating.

- [ ] **Step 3: Run the probe for 40 strokes** (about 20 min; the strokes are npz cache hits in `/home/server/srm-forge/cache-bike`), in the background:

```bash
cd /home/server/srm-forge/.worktrees/rating-memory-before
env PYTHONPATH=src systemd-run --user --scope -p MemoryMax=24G -p MemorySwapMax=0 \
  /home/server/srm-forge/.venv/bin/python -u examples/rating_memory_probe.py \
  /home/server/srm-forge/runs/bike-smoke-loss2/setups/r15-jacket-1-e09b86041e59.srm-setup.json \
  --cache-dir /home/server/srm-forge/cache-bike --every 5 --max-strokes 40 \
  --json /home/server/srm-forge/.worktrees/rating-memory/docs/validation/rating_memory_before.json
```

Expected: `status` "cancelled", `n_strokes` 40, `slope_mb` 95 to 105, `anon_mb` rising with `rss_mb`. If the slope is outside 95 to 105, record the value and say so in Task 6; do not change the plan's code.

- [ ] **Step 4: Run the wire-mode timing record before the fix** (about 1 h, after step 3 ends), in the background: from the before worktree, `env PYTHONPATH=src systemd-run --user --scope -p MemoryMax=24G -p MemorySwapMax=8G /home/server/srm-forge/.venv/bin/python -u examples/rating_timing.py --cache-dir /home/server/srm-forge/runs/rating-memory/cache --json /home/server/srm-forge/runs/rating-memory/timing_before.json`. Expected: exit 0, `rated` true. If the scope is OOM-killed, record that in Task 6 and rely on the fast tests for wire mode.

- [ ] **Step 5: Commit the before record** (from the branch worktree): `git add docs/validation/rating_memory_before.json && git commit -m "docs: rating memory before the fix (probe, 40 strokes)"`.

Tasks 3 to 5 can go on while step 4 runs.

### Task 3: AC copper parts held with the stroke

**Files:**
- Modify: `src/srmapp/losses.py` (`StrokeLoss`)
- Modify: `src/srmapp/thermal_load.py` (`point_heat`, new `stroke_ac_parts`)
- Test: `tests/app/test_thermal_load.py`

**Interfaces:**
- Produces: `StrokeLoss.ac_parts: tuple[float, float] | None = None` (last field; skin and proximity in W at the winding and temperature of the context that dropped the fields; None while the fields are held). `stroke_ac_parts(stroke: StrokeLoss, trace: StrokeTrace, winding: Winding, wire, machine: RadialSRMParams, t_ref_c: float, rpm: float) -> tuple[float, float]` in `srmapp/thermal_load.py`: the AC block of `point_heat` moved out, unchanged. `point_heat` keeps its signature; with `wire` given it uses `stroke.ac_parts` when not None, else `stroke_ac_parts(stroke, trace, winding, wire, machine, t_ref_c, rpm)`.

- [ ] **Step 1: Write the failing tests** in `tests/app/test_thermal_load.py`. Add a helper `_synthetic(static, rng)` that returns `(StrokeLoss, StrokeTrace)` with no solve: `StrokeFields(angles=np.arange(12) * tau / 12, stator=IronWaveforms(np.zeros((12, 1, 2)), 1, tau, ...), rotor=..., b_coil=rng.normal(0, 0.5, (12, 9, 2)), coil_side=np.array(["coil_A1+"] * 9), coil_areas=rng.uniform(1e-6, 2e-6, 9))` with `tau = 2 * math.pi / M.n_rotor_poles`, sides from the stator and rotor iron counts of `static` (as `test_density_mode_no_ac` builds them) with `element_w=rng.uniform(0, 1e-3, n)`, and `StrokeTrace(0, 0, 0, cur, cur, 1.0, 8.0, 1.0)` with `cur = 20.0 * np.clip(np.sin(np.pi * np.arange(12) / 11), 0, None)`. Use `rng = np.random.default_rng(7)`.

```python
def _same(a, b):
    return (np.array_equal(a.iron_w_per_m3, b.iron_w_per_m3) and
            (a.i_rms, a.skin_ref_w, a.prox_ref_w, a.t_ref_c, a.notes, a.windage_w, a.friction_w) ==
            (b.i_rms, b.skin_ref_w, b.prox_ref_w, b.t_ref_c, b.notes, b.windage_w, b.friction_w))

def test_stroke_ac_parts_match_point_heat(rig):
    static, dom, _ = rig
    sl, trace = _synthetic(static, np.random.default_rng(7))
    h = point_heat(sl, trace, dom, static, W, WIRE, M, 120.0, 1.3, 3000.0)
    parts = stroke_ac_parts(sl, trace, W, WIRE, M, 120.0, 3000.0)
    assert (h.skin_ref_w, h.prox_ref_w) == parts and parts[0] >= 0 and parts[1] > 0

def test_held_stroke_gives_the_same_heat(rig):
    static, dom, _ = rig
    sl, trace = _synthetic(static, np.random.default_rng(7))
    held = dataclasses.replace(sl, fields=None, ac_parts=stroke_ac_parts(sl, trace, W, WIRE, M, 120.0, 3000.0))
    for wire, kept in ((WIRE, held), (None, dataclasses.replace(sl, fields=None))):
        assert _same(point_heat(sl, trace, dom, static, W, wire, M, 120.0, 1.3, 3000.0),
                     point_heat(kept, trace, dom, static, W, wire, M, 120.0, 1.3, 3000.0))

def test_stroke_loss_holds_no_ac_parts_by_default():
    assert StrokeLoss(None, (), {}, 0.0).ac_parts is None
```

- [ ] **Step 2: Run them to see them fail.** Run: `PYTHONPATH=src python -m pytest tests/app/test_thermal_load.py -m "not slow" -v`. Expected: FAIL (`stroke_ac_parts` not defined, `ac_parts` unknown).

- [ ] **Step 3: Add `StrokeLoss.ac_parts`** and **`stroke_ac_parts`**, and change `point_heat` as the Interfaces block says. Do not change how any number is computed.

- [ ] **Step 4: Run the tests.** Run: `PYTHONPATH=src python -m pytest tests/app/test_thermal_load.py tests/app/test_copper_ac.py -m "not slow" -v`. Expected: all pass.

- [ ] **Step 5: Commit.**

```bash
git add src/srmapp/losses.py src/srmapp/thermal_load.py tests/app/test_thermal_load.py
git commit -m "srmapp: AC copper parts can be held with a stroke"
```

### Task 4: The held stroke keeps no fields

**Files:**
- Modify: `src/srmapp/thermal.py` (`ThermalContext.stroke`, lines 296-315; import `stroke_ac_parts`)
- Modify: `src/srmapp/__init__.py` (`__version__ = "0.15.1"`)
- Test: `tests/app/test_thermal_drag.py`

**Interfaces:**
- Consumes: `stroke_ac_parts` and `StrokeLoss.ac_parts` (Task 3).
- Produces: every value in `ThermalContext.strokes` is None or `(trace, sl)` with `sl.fields is None`; `sl.ac_parts` is None in density mode and `stroke_ac_parts(full_sl, trace, self.hot, self.wire, self.machine, self.limit, rpm)` in wire mode.

- [ ] **Step 1: Write the failing tests** in `tests/app/test_thermal_drag.py`. In `warm_ctx` set `ctx.wire, ctx.machine, ctx.limit = None, None, 120.0`, and let the stub return `fields=types.SimpleNamespace(a=a_of(len(starts)), b_coil="B")`. Change `test_stored_strokes_still_drop_the_solution` to assert `all(v[1].fields is None for v in ctx.strokes.values())`. Add:

```python
def test_held_stroke_keeps_no_fields(monkeypatch):
    ctx, _ = warm_ctx(monkeypatch)
    run(ctx, 10.0)
    (trace, sl), = ctx.strokes.values()
    assert sl.fields is None and sl.ac_parts is None and sl.iron_w == 1.0
    assert ctx.warm[0][1][0, 0] == 1.0          # the warm start still holds the solution

def test_wire_mode_holds_the_ac_parts(monkeypatch):
    ctx, _ = warm_ctx(monkeypatch)
    ctx.wire, ctx.machine = "wire", "machine"
    calls = []
    monkeypatch.setattr(th, "stroke_ac_parts",
                        lambda sl, trace, *a: calls.append((sl.fields.b_coil, a)) or (2.0, 3.0))
    run(ctx, 10.0)
    (_, sl), = ctx.strokes.values()
    assert sl.fields is None and sl.ac_parts == (2.0, 3.0)
    assert calls == [("B", (ctx.hot, "wire", "machine", 120.0, RPM))]   # computed on the full stroke, _heat's arguments

def test_cached_stroke_is_stripped_and_not_held_warm(monkeypatch):
    ctx, _ = warm_ctx(monkeypatch, a_of=lambda n: None)     # an npz cache hit carries no node vectors
    run(ctx, 10.0)
    assert ctx.warm == [] and all(v[1].fields is None for v in ctx.strokes.values())

def test_no_trace_holds_none(monkeypatch):
    ctx, starts = warm_ctx(monkeypatch)
    monkeypatch.setattr(th, "min_copper_stroke", lambda *a: None)
    run(ctx, 10.0)
    assert list(ctx.strokes.values()) == [None] and starts == []
```

- [ ] **Step 2: Run them to see them fail.** Run: `PYTHONPATH=src python -m pytest tests/app/test_thermal_drag.py -v`. Expected: the new tests and the changed one FAIL (`fields` still held).

- [ ] **Step 3: Change `ThermalContext.stroke`.** Replace the line `sl = dataclasses.replace(sl, fields=dataclasses.replace(sl.fields, a=None))` with: compute `ac = None if self.wire is None else stroke_ac_parts(sl, trace, self.hot, self.wire, self.machine, self.limit, rpm)`, then `sl = dataclasses.replace(sl, fields=None, ac_parts=ac)`, with a one-line comment: the rating reads only the loss results; the fields (about 100 MB per stroke) stay in the npz cache. Keep the warm-list line before it. Set srmapp `__version__ = "0.15.1"`.

- [ ] **Step 4: Run the tests.** Run: `PYTHONPATH=src python -m pytest tests/app/test_thermal_drag.py tests/app/test_thermal_load.py tests/app/test_thermal_check.py -m "not slow" -v`. Expected: all pass.

- [ ] **Step 5: Commit.**

```bash
git add src/srmapp/thermal.py src/srmapp/__init__.py tests/app/test_thermal_drag.py
git commit -m "srmapp 0.15.1: a held rating stroke keeps no fields"
```

### Task 5: An interrupted finalist is rated again on resume

**Files:**
- Modify: `src/srmapp/bike_search.py` (`rate_finalists`, new constants)
- Test: `tests/app/test_app_bike_search.py`

**Interfaces:**
- Produces: `TRANSIENT_STATUSES = ("WorkerCrashed", "BrokenProcessPool", "MemoryError")`, `MAX_RATING_ATTEMPTS = 3` in `srmapp/bike_search.py`; the line kind `"interrupted"` with keys `kind`, `id`, `ratio`, `cooling`, `seed`, `run_hash` (copied from the design line), `rank`, `status`, `error`, `feasible` (False), `seconds`.

- [ ] **Step 1: Write the failing tests** in `tests/app/test_app_bike_search.py`, with the existing `FakeRate`, `_run_loss`, `_lspec` and `_lines`.

```python
def test_crashed_finalist_is_rated_again_on_resume(tmp_path):
    assert _run_loss(tmp_path, _lspec(), FakeRate(hook=lambda n: "WorkerCrashed" if n == 1 else None))
    lines = _lines(tmp_path)
    (inter,) = [x for x in lines if x["kind"] == "interrupted"]
    assert inter["rank"] == 1 and inter["status"] == "WorkerCrashed"
    assert [x["rank"] for x in lines if x["kind"] == "rated"] == [2]
    again = FakeRate()
    assert _run_loss(tmp_path, _lspec(), again)
    assert [c[0] for c in again.calls] == [inter["id"]]
    assert sorted(x["rank"] for x in _lines(tmp_path) if x["kind"] == "rated") == [1, 2]

def test_crash_cap_writes_a_failed_line(tmp_path):
    for n in range(MAX_RATING_ATTEMPTS):
        assert _run_loss(tmp_path, _lspec(), FakeRate(hook=lambda k: "WorkerCrashed"))
        assert len([x for x in _lines(tmp_path) if x["kind"] == "rated"]) == (2 if n == MAX_RATING_ATTEMPTS - 1 else 0)
    rated = [x for x in _lines(tmp_path) if x["kind"] == "rated"]
    assert all(x["status"] == "WorkerCrashed" and x["error"].startswith("WorkerCrashed in 3 attempts") for x in rated)
    assert len([x for x in _lines(tmp_path) if x["kind"] == "interrupted"]) == 2 * (MAX_RATING_ATTEMPTS - 1)
    again = FakeRate()
    assert _run_loss(tmp_path, _lspec(), again) and again.calls == []

def test_raised_memory_error_is_an_interruption(tmp_path):
    class Oom(FakeRate):
        def __call__(self, inputs, *, case_id, **kw):
            super().__call__(inputs, case_id=case_id, **kw)
            raise MemoryError("no memory")
    assert _run_loss(tmp_path, _lspec(), Oom())
    lines = _lines(tmp_path)
    assert not [x for x in lines if x["kind"] == "rated"]
    assert [x["status"] for x in lines if x["kind"] == "interrupted"] == ["MemoryError", "MemoryError"]

def test_crash_while_stopping_writes_nothing(tmp_path):
    state = {}
    rate = FakeRate(hook=lambda n: state.update(stop=True) or "WorkerCrashed")
    assert not _run_loss(tmp_path, _lspec(), rate, stop=lambda: state.get("stop", False))
    assert not [x for x in _lines(tmp_path) if x["kind"] in ("rated", "interrupted")]

def test_interrupted_line_leaves_report_and_export_working(tmp_path):
    spec = _lspec()
    assert _run_loss(tmp_path, spec, FakeRate(hook=lambda n: "WorkerCrashed" if n == 1 else None))
    (w,) = winners(_lines(tmp_path), spec.finalists).values()
    assert w.pending and w.rated_of == (1, 2)
    export_setups(spec, tmp_path)                     # reads every line's run key; must not raise
    main(["report", str(tmp_path)])
```

The existing `test_failed_finalist_is_not_rated_again` and `test_raising_finalist_is_written_failed_and_not_retried` (RuntimeError) stay unchanged: other failures stay permanent.

- [ ] **Step 2: Run them to see them fail.** Run: `PYTHONPATH=src python -m pytest tests/app/test_app_bike_search.py -v -k "crash or interrupt or memory_error"`. Expected: FAIL (`MAX_RATING_ATTEMPTS` not defined).

- [ ] **Step 3: Change `rate_finalists`.** Count the earlier `interrupted` lines per id from the lines read for the cooling. Take `(status, error)` from the exception (`type(exc).__name__`, `str(exc)`) or from `ev`. When `status in TRANSIENT_STATUSES` and `stop()` is false: `tries = earlier + 1`; when `tries < MAX_RATING_ATTEMPTS`, append the `interrupted` line, print `ratio R cooling: interrupted ID rank K STATUS (attempt T of 3); run again to rate it`, log a warning, and continue; else write the failed rated line as today with `error = f"{status} in {tries} attempts: {error}"`. Keep the stop checks where they are, so a stop writes nothing. Update the docstring: transient failures are rated again on resume, at most `MAX_RATING_ATTEMPTS` times; other failures are written and not retried.

- [ ] **Step 4: Run the bike search tests.** Run: `PYTHONPATH=src python -m pytest tests/app/test_app_bike_search.py -v`. Expected: all pass.

- [ ] **Step 5: Commit.**

```bash
git add src/srmapp/bike_search.py tests/app/test_app_bike_search.py
git commit -m "srmapp: an interrupted finalist rating is retried on resume"
```

### Task 6: After measurements and the results record

**Files:**
- Create: `docs/validation/rating_memory_after.json`
- Modify: `docs/r5-thermal-results.md` (new section "Rating memory (srmapp 0.15.1)" at the end)

**Interfaces:**
- Consumes: the before records of Task 2, the code of Tasks 3 to 5.

- [ ] **Step 1: Run the probe for the whole evaluation** of `e09b86041e59` from the branch worktree (all strokes are npz cache hits; about 1 to 1.5 h), in the background, after Task 2 step 4 ended:

```bash
cd /home/server/srm-forge/.worktrees/rating-memory
env PYTHONPATH=src systemd-run --user --scope -p MemoryMax=24G -p MemorySwapMax=0 \
  /home/server/srm-forge/.venv/bin/python -u examples/rating_memory_probe.py \
  /home/server/srm-forge/runs/bike-smoke-loss2/setups/r15-jacket-1-e09b86041e59.srm-setup.json \
  --cache-dir /home/server/srm-forge/cache-bike --every 10 --json docs/validation/rating_memory_after.json
```

Pass: `status` "ok", `hwm_mb` below 4096, `slope_mb` below 2, `cg_swap_mb` 0 in every sample, and the four kW/kg values and the winding equal the rated line of `e09b86041e59` in `/home/server/srm-forge/runs/bike-smoke-loss2/search.jsonl` exactly (`==` on the floats read from both JSON files; the recorded values are 0.2618372445016184, 1.095990278298195, 1.2303845681535377, 1.5614606532793365, winding 42 turns, 1 path, 147.2773611618267 A). Check it with a short Python comparison and paste its output into the results section. A difference is a failure: stop and diagnose (superpowers:systematic-debugging), do not record a pass.

- [ ] **Step 2: Run the wire-mode timing record after the fix** with the same cache: from the branch worktree, `env PYTHONPATH=src systemd-run --user --scope -p MemoryMax=24G -p MemorySwapMax=0 /home/server/srm-forge/.venv/bin/python -u examples/rating_timing.py --cache-dir /home/server/srm-forge/runs/rating-memory/cache --json /home/server/srm-forge/runs/rating-memory/timing_after.json`, then `python examples/rating_compare.py /home/server/srm-forge/runs/rating-memory/timing_before.json /home/server/srm-forge/runs/rating-memory/timing_after.json`. Pass: exit 0 and every printed worst difference 0.0. (If Task 2 step 4 was OOM-killed, write that instead and keep this step's after record for its timing.)

- [ ] **Step 3: Write the results section** in `docs/r5-thermal-results.md`: the cause in two lines (with a pointer to the research note), a table before and after (strokes, RSS slope MB per stroke, peak RSS, peak cgroup memory, swap, anon at the last sample, run time), the equality results of steps 1 and 2, and the arithmetic of Decision 7. Short, in the style of the file.

- [ ] **Step 4: Commit.**

```bash
git add docs/validation/rating_memory_after.json docs/r5-thermal-results.md
git commit -m "docs: rating memory after the fix"
```

### Task 7: Run guide and CLAUDE.md

**Files:**
- Modify: `docs/bike-search.md` (Time, Launch, Resume sections)
- Modify: `CLAUDE.md`

- [ ] **Step 1: Update `docs/bike-search.md`.**
  - Launch: the run line becomes `systemd-run --user --unit=bike-smoke --collect -p WorkingDirectory=$PWD -p KillMode=mixed -p TimeoutStopSec=600 -p SuccessExitStatus=143 -p MemoryHigh=20G -p MemoryMax=24G -p MemorySwapMax=4G -p OOMPolicy=stop --setenv=PYTHONPATH=src .venv/bin/python -u -m srmapp.bike_search run ...` (same continuation layout as now). One line per setting on what it does: `MemoryHigh` slows the unit and takes back page cache first, `MemoryMax` is the last limit, `MemorySwapMax` makes a job that does not fit fail in minutes, `OOMPolicy=stop` ends the unit cleanly on an OOM kill. Finalists are rated one at a time; do not start two units on one cache.
  - Time: replace the sentences on 24 GB and the open `OOMPolicy` input with the measured after numbers of Task 6 (peak RSS, run time from cache).
  - Resume: an OOM stop (unit result `oom-kill`) and a stop resume with the same line. A finalist whose rating ends with `WorkerCrashed`, `BrokenProcessPool` or `MemoryError` gets an `interrupted` line and is rated again on the next run, at most 3 attempts; the third writes a failed rated line. A kill of the main process writes nothing; that finalist is rated again on every restart.
  - Add "Open: the start cost of the 8-worker pool that each stroke cache miss spawns (about 300 per rating) is not measured. Measure it with the probe's sample times on a run with an empty stroke cache against `--workers 1`. No finalist pool or speed pool is built." under "Before part 6".

- [ ] **Step 2: Update `CLAUDE.md`.**
  - In Thermal item 8 ("Strokes are cached per (speed, torque) ..."): the held stroke keeps no fields (the B arrays stay only in the npz cache); in wire mode the stroke's skin and proximity loss are computed when it is made and held as `StrokeLoss.ac_parts` (srmapp 0.15.1).
  - In the bike search paragraph: srmapp is 0.15.1; transient finalist failures (`TRANSIENT_STATUSES`) write an `interrupted` line and are retried on resume up to `MAX_RATING_ATTEMPTS` (3); the service line uses `MemoryHigh=20G`, `MemoryMax=24G`, `MemorySwapMax=4G`, `OOMPolicy=stop`, `KillMode=mixed` (`docs/bike-search.md`); the measured peak RSS of one rating (Task 6).
  - Commands: add `python examples/rating_memory_probe.py SETUP --cache-dir DIR [--every N] [--max-strokes N] [--json PATH]   # RSS and cgroup memory of one case evaluation every N strokes (run in a systemd-run --user --scope)`.

- [ ] **Step 3: Commit.**

```bash
git add docs/bike-search.md CLAUDE.md
git commit -m "docs: rating memory policy and resume rule"
```

### Task 8: Full suites, PR and CI

**Files:** none new.

- [ ] **Step 1: Start the two slow thermal tests in the background** (once): `PYTHONPATH=src python -m pytest "tests/app/test_thermal_check.py::test_check_matches_rating_8_6" "tests/app/test_thermal_check.py::test_fields_out_leaves_the_rating_unchanged" -m slow -v`. Expected: 2 passed.
- [ ] **Step 2: Run the fast app set** (about 40 min): `PYTHONPATH=src python -m pytest tests/app -m "not slow" -q`. Expected: all pass.
- [ ] **Step 3: Run the CI `rest` set** (about 20 min): `PYTHONPATH=src python -m pytest -m "not slow" --ignore=tests/app -q`. Expected: all pass. This includes `tests/web` and the engine-digest pin test (`tests/maps/test_engine_revision.py`, which must pass unchanged since srmcore is not touched).
- [ ] **Step 4: Run `tests/web` alone once more** and check that no web test pins the srmapp version: `PYTHONPATH=src python -m pytest tests/web -m "not slow" -q`. Expected: all pass.
- [ ] **Step 5: Push the branch and open the PR** (title "srmapp 0.15.1: rating memory fix and finalist interruption rule"; body: the cause, the fix, the before/after table of Task 6, the decisions, the suites run). Wait for CI green on all four parts. Fix any failure at its root and re-run only the failing part locally first.

### Task 9: Step report, merge, project records

**Files:**
- Create: `docs/reports/bike-v1-rating-memory.md` (from `docs/reports/TEMPLATE.md`)
- Modify: `docs/reports/README.md` (one row: `| Bike v1, rating memory | Rating memory fix, finalist interruption rule | <merge date> | #<n> | [bike-v1-rating-memory.md](bike-v1-rating-memory.md) |`)

- [ ] **Step 1: Merge the PR** after CI is green (merge commit, as the earlier bike steps), then `git pull` main.
- [ ] **Step 2: Write the report** in the style rules of `docs/writing-plan.md`: Goal (the tracker row and its done-when), What shipped (Tasks 1, 3, 4, 5, 7), Results (the table of Task 6, the equality checks, the suites and CI run), Decisions (Decisions 1 to 6 of this plan, one line each, dated 2026-11-30, builder), Open after this step (pool spawn cost; main-process kills have no attempt count; the full search not started yet), Evidence (CI run ids, the slow tests, the probe records).
- [ ] **Step 3: Commit the report and the README row to main** (Markdown only, direct to main) and push: `git add docs/reports/bike-v1-rating-memory.md docs/reports/README.md && git commit -m "Step report: rating memory fix, PR #<n>" && git push origin main`.
- [ ] **Step 4: Update the project records** as `CLAUDE.md` requires: the Notion project-history page (the bike section and a dated row for the merge), the Tracker row "Finalist rating needs 24 GB and 3 h ..." (Done only when its "Done when" holds: merged, CI green, results in the repo and the project doc), a new Tracker row for the pool spawn cost (open, ranked after the full search), the progress page lead and "Path to the bike motor", and the wiki Owner summary (plain names, at most 5 lines, accuracy against the 10 to 15 % target unchanged by this step).
- [ ] **Step 5: Remove the before worktree**: `git worktree remove /home/server/srm-forge/.worktrees/rating-memory-before`.
