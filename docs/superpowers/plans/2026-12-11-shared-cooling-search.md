# Search once per (ratio, seed), shared by the coolings — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development. Steps use checkbox (`- [ ]`) syntax.

**Goal:** A study with several coolings runs the loss-only search once per (ratio, seed) and gives the other coolings the same design lines without evaluating again; only the finalist ratings run per cooling.

**Architecture:** In `srmapp.study.run_all`, the first cooling of `spec.coolings` (in spec order) for a (ratio, seed) runs `run_search` as today. Every later cooling of that (ratio, seed) derives its design and summary lines from the first cooling's lines: key fields, `run_hash`, `cooling_note` and `binding` are rewritten for its own requirements; everything the evaluation measured is copied. A derived line carries `shared_from: <first cooling>`.

**Evidence:** owner decision 2026-12-11 (build "search once" first). Smoke study 7843623a: all 6 designs gave identical feasible, em_peak_kw_per_kg, continuous_loss_w_per_kg, mass, winding, binding, status and ratios under jacket, spray_nozzle and spray_shaft. The search time for the two spray coolings was 34 min each against 58 min for the jacket (maps cached, scans repeated).

## Global Constraints

- Only loss-only studies (every study today) share; the finalist ratings, `_finish_ratio`, winners, export and the report stay per (ratio, cooling) and unchanged.
- A derived line equals the line a fresh evaluation under that cooling would write, apart from `seconds` (0.0 for a derived line) and `shared_from`. Prove the "equal" part with a test that runs a tiny search under two coolings both ways (shared and not shared) and compares the lines field by field (ignore `seconds`, `shared_from`).
- Resume: a stop after some derived lines were written derives only the missing ids; a run key whose summary exists is skipped as today; if the first cooling's summary is missing when a later cooling's turn comes, the later cooling waits (keys of one (ratio, seed) run in spec cooling order, first cooling first — check `run_keys` ordering and make it so if not).
- A cooling the thermal model refuses (`MissingCoolingData`) shows at the finalist rating as "not thermally rated" (as today a refused rating does); say this in the `run_all` docstring.
- `run_hash` and `check_run_hashes` unchanged; old study folders still resume (they hold per-cooling lines already; a key with a summary is skipped).
- srmapp 0.20.1; srmweb unchanged unless a web test pins line fields (then say so).
- Comments describe the code as it is.

## Task 1: shared search lines

**Files:** `src/srmapp/study.py` (`run_all`, `run_keys` if needed, a helper `derive_lines(source_lines, key, rhash, req, margin, first_cooling) -> list[dict]`), `src/srmapp/__init__.py` 0.20.1; tests in `tests/app/test_app_study.py` (or the file that tests `run_all`; reuse its stubbed `run_search` fixtures).

- [ ] Tests first: (a) with 3 coolings, `run_search` is called once per (ratio, seed); (b) derived lines equal fresh lines field by field (see Global Constraints); (c) resume after a stop in the middle of deriving writes each id once; (d) the summary line of a derived key has the right key fields and run hash; (e) `cooling_note` is the spray-only note on a spray-only cooling's derived lines and "" on the jacket's; (f) finalists are still rated once per (ratio, cooling).
- [ ] Implement; run `tests/app/test_app_study*.py tests/app/test_app_bike_search.py tests/web/test_web_studies.py -m "not slow"`.
- [ ] Docs: one sentence in CLAUDE.md (Generate stage 1 / bike search paragraph) and `docs/bike-search.md`.
- [ ] Commit `feat(srmapp): one loss-only search per ratio and seed, shared by the coolings` + Co-Authored-By trailer.
