# Bike search stroke pruning Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let the full bike search (ratios 8, 12, 15; 5 finalists each) fit on the LattePanda disk by deleting the stroke field files a run made once its result line is written, and by stopping cleanly before the disk runs out.

**Architecture:** `srmapp.bike_search` takes a snapshot of `<cache_dir>/strokes/*.npz` before each `run_search` call and before each finalist's `evaluate_design`, and deletes the files that were not in the snapshot after the matching lines are written. Only files the window made are deleted, so maps, thermal fields and older strokes stay. Before each finalist and each run key, the run stops (as a `stop`, resumable) when the cache disk has less than `MIN_FREE_BYTES` free.

**Tech Stack:** Python 3.12, pytest; `pathlib`, `shutil.disk_usage`.

**Spec:** none; the owner asked for it on 2026-12-05 ("delete each finalist's strokes after its rating", answer "ok" to the plan). Disk numbers: free 158 GB plus the 100 GB bike stroke delete; one stroke file 31 to 51 MB; a finalist rating 510 to about 825 strokes (26 to 42 GB); 15 finalists 390 to 630 GB, about 70 GB for the ranking of 72 designs (estimate).

## Global Constraints

- srmapp 0.18.0 becomes 0.18.1 (`src/srmapp/__init__.py`). srmcore, srmweb and `web/` do not change. No change to `run_hash`; it holds the srmapp version, so a 0.18.0 output folder is refused on resume (the full search starts in a new folder anyway).
- Pruning is on by default; `python -m srmapp.bike_search run ... --keep-strokes` turns it off.
- Delete only `*.npz` files directly in `<cache_dir>/strokes/` that are not in the snapshot; never `*.tmp.npz` (a write in progress), never anything outside `strokes/`.
- `MIN_FREE_BYTES = 60 * 2**30` (60 GiB: one finalist at the high end, 42 GB, plus margin).
- A low-disk stop returns False from `run_all` like a signal stop and writes no line for the item it did not start; the CLI then exits non-zero with a message naming the free space.
- Plain words in messages and docs (`docs/writing-plan.md`).
- Commits end with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

## Review Focus

- The web app and the search share one cache directory: a snapshot diff would delete strokes the web app wrote during the window. The guide must say the search uses its own cache directory; the code needs no lock.
- A finalist killed mid-rating leaves its strokes; on resume they are reused (not in the new snapshot either, so they are pruned after the retry). Test: a pre-existing stroke file survives a finalist window.
- A rated line that is a failure (non-transient) still prunes; an `interrupted` line also prunes (the retry re-solves; disk wins over the retry time).
- `--keep-strokes` leaves every file.
- The low-disk check must run before the item starts, not after, and must not write a partial line.

---

### Task 1: Stroke snapshot and prune helpers

**Files:**
- Modify: `src/srmapp/bike_search.py`
- Test: `tests/app/test_app_bike_search.py` (APPEND; never replace existing tests)

**Interfaces:**
- Produces: `stroke_files(cache_dir: Path) -> frozenset[Path]` (the `*.npz` files directly in `cache_dir / "strokes"` whose name does not end in `.tmp.npz`; empty when the folder is missing) and `prune_strokes(cache_dir: Path, before: frozenset[Path]) -> int` (deletes `stroke_files(cache_dir) - before`, missing files ignored, returns the count); `MIN_FREE_BYTES`; `disk_low(cache_dir: Path) -> int | None` (free bytes when below `MIN_FREE_BYTES`, else None; uses `shutil.disk_usage` on the cache dir, or its nearest existing parent).

- [ ] **Step 1: Write the failing tests**

```python
def test_prune_deletes_only_new_stroke_files(tmp_path):
    s = tmp_path / "strokes"; s.mkdir()
    (s / "old.npz").write_bytes(b"x"); (tmp_path / "map_a.h5").write_bytes(b"x")
    before = stroke_files(tmp_path)
    (s / "new.npz").write_bytes(b"x"); (s / "w.123.tmp.npz").write_bytes(b"x")
    assert prune_strokes(tmp_path, before) == 1
    assert sorted(p.name for p in s.iterdir()) == ["old.npz", "w.123.tmp.npz"]
    assert (tmp_path / "map_a.h5").exists()

def test_stroke_files_without_folder_is_empty(tmp_path):
    assert stroke_files(tmp_path) == frozenset()

def test_disk_low(tmp_path, monkeypatch):
    usage = lambda p: shutil._ntuple_diskusage(100, 90, 10)
    monkeypatch.setattr(shutil, "disk_usage", usage)
    assert disk_low(tmp_path / "not-yet") == 10
    monkeypatch.setattr(shutil, "disk_usage", lambda p: shutil._ntuple_diskusage(0, 0, MIN_FREE_BYTES))
    assert disk_low(tmp_path) is None
```

- [ ] **Step 2:** Run `PYTHONPATH=src python -m pytest tests/app/test_app_bike_search.py -k "prune or stroke_files or disk_low" -q`; expect FAIL (names not defined).
- [ ] **Step 3:** Implement the three functions and the constant in `src/srmapp/bike_search.py`.
- [ ] **Step 4:** Run the same command; expect PASS.
- [ ] **Step 5:** Commit `feat(srmapp): stroke snapshot, prune and low-disk helpers for the bike search`.

### Task 2: Prune and low-disk stop in the run

**Files:**
- Modify: `src/srmapp/bike_search.py` (`run_all`, `rate_finalists`, `_finish_ratio`, `_run`, the `run` sub-parser), `src/srmapp/__init__.py` (0.18.1)
- Test: `tests/app/test_app_bike_search.py` (APPEND)

**Interfaces:**
- Consumes: Task 1.
- Produces: `run_all(..., keep_strokes: bool = False)` and `rate_finalists(..., keep_strokes: bool = False)`; `run_all` and `rate_finalists` return False on a low-disk stop and set a module-level reason the CLI prints (or return it any simple way; the CLI message reads `stopped: <N> GB free on <cache_dir>, below 60 GB; free space and run again to resume`).

Rules:
- `run_all`: before each run key that needs `run_search`, check `disk_low`; low → return False. Take `before = stroke_files(cache_dir)` before `run_search`; after the summary line is written, `prune_strokes(cache_dir, before)` unless `keep_strokes`. A stopped search (cancel or low disk) does not prune (resume reuses them).
- `rate_finalists`: before each finalist that is rated, check `disk_low`; low → return False with no line. Take `before` before `evaluate_design`; after its `rated` or `interrupted` line is written, prune unless `keep_strokes`. A `stop` return does not prune.
- `_run`: add `--keep-strokes` (store_true) to the `run` sub-parser and pass it; on a low-disk stop exit with the message and code 1 (a signal stop keeps `128 + signum`).

- [ ] **Step 1: Write the failing tests** (use the file's `_run_loss`, `_lspec`, `FakeRate`; make `FakeRate`'s hook or a wrapper write a file into `tmp_path / "cache" / "strokes"` per call, and pre-create `old.npz` there)
  - `test_finalist_strokes_pruned_after_each_rating`: after `_run_loss`, `strokes/` holds only `old.npz`; with a check inside the fake that, at the second call, the first call's file is already gone.
  - `test_keep_strokes_leaves_files`: `run_all(..., keep_strokes=True)` (call `run_all` directly with the same patches) leaves every written file.
  - `test_interrupted_finalist_also_prunes`: hook returns `"WorkerCrashed"` once; after the run the file of that call is gone.
  - `test_low_disk_stops_before_the_finalist`: patch `srmapp.bike_search.disk_low` to return 1 from the first finalist on (search keys pass); `run_all` returns False, no `rated` line exists, and `evaluate_design` was never called.
  - `test_search_strokes_pruned_after_the_run_summary`: make `Fake` (the stage-2 fake) write a stroke file per design; after the run only `old.npz` is left.
  - `test_cli_low_disk_message(tmp_path, monkeypatch, capsys)`: through `main(["run", ...])` with `disk_low` patched to 5 * 2**30, `SystemExit` code 1 and the message names "below 60 GB".
- [ ] **Step 2:** Run `PYTHONPATH=src python -m pytest tests/app/test_app_bike_search.py -q`; the new tests FAIL, the old ones pass.
- [ ] **Step 3:** Implement the rules above; bump srmapp to 0.18.1.
- [ ] **Step 4:** Run `PYTHONPATH=src python -m pytest tests/app/test_app_bike_search.py tests/app/test_app_version.py -q` (or the file that pins the version, `grep -rn "0.18.0" tests`); expect PASS.
- [ ] **Step 5:** Commit `feat(srmapp): bike search deletes each run's strokes and stops before the disk runs out (0.18.1)`.

### Task 3: Guide, docs, PR

**Files:**
- Modify: `docs/bike-search.md` (stroke pruning on by default, `--keep-strokes`, the 60 GB stop, use a cache directory the web app does not use), `CLAUDE.md` (the bike search command paragraph: one sentence each for pruning and the low-disk stop; srmapp 0.18.1).

- [ ] **Step 1:** Edit the two docs.
- [ ] **Step 2:** Fast suite `PYTHONPATH=src python -m pytest tests/app -m "not slow" -q`; expect PASS.
- [ ] **Step 3:** Commit, push branch `search-stroke-pruning`, open the PR, wait for CI green, merge (merge commit), pull main.
- [ ] **Step 4:** Step report `docs/reports/bike-v1-stroke-pruning.md` from `docs/reports/TEMPLATE.md` and its README row (Markdown, straight to main); Notion: project history row and section, Tracker row Done, the "Full bike search" row's status note (disk now fits: peak about 70 GB ranking plus one finalist up to 42 GB, under the free space).
