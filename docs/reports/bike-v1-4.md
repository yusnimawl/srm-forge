# Bike v1, part 4: bike search command

Merged 2026-11-29, PR #49. Versions after the merge: srmapp 0.13.0 (srmcore 0.8.0 and srmweb 0.12.3 unchanged).
Plan `docs/superpowers/plans/2026-11-29-bike-search-command.md`. Run guide `docs/bike-search.md`.

## Goal

Run the bike search for several total ratios, seeds and coolings from one spec file, with one result line per design, a resume after a stop or a restart, and a side-by-side report of each ratio's winner. Done when: the command runs from the spec, a second run of the same line skips finished designs, and the report applies the same winner rule as the search.

## What shipped

- `python -m srmapp.bike_search run SPEC OUT_DIR --cache-dir DIR`: one line per finished design in `OUT_DIR/search.jsonl`, one summary line per finished run key (ratio, cooling, seed). It takes a lock, refuses a changed spec or a new srmapp or srmcore version on an old directory (run hash), refuses a cache directory under /tmp, and stops cleanly on SIGTERM or SIGINT (no line for the design in flight, exit 128 plus the signal number).
- `report OUT_DIR`: one column per ratio and cooling, seeds pooled, the winner with mass and kW/kg, and the lighter designs that fail only the rated set. It reads the file and never writes.
- `run_search` gains `on_evaluation(evaluation, seconds)` and `done` (designs already finished): they are skipped but still count for the shortlist budget, the per-pole-set cap and the same-failure stop, so a resumed run picks the same designs. The winner rule moved into module functions that `SearchResult` and the report share.
- Spec files `examples/bike_search_smoke.json` (1 run key) and `examples/bike_search.json` (6 run keys), both with the jacket cooling only.

## Results

| Check or measurement | Value | Where measured |
| --- | --- | --- |
| Fast suite, app and web | 876 passed, 1 skipped (35 min) | LattePanda, branch before the last spec change |
| CI on the merged head (aefb3b7) | 9 of 9 checks pass | GitHub, PR #49 |
| Bike search tests | 26 pass with `evaluate_stage2` mocked | `tests/app/test_app_bike_search.py` |
| Smoke spec, 12 candidates, seed 0, ratio 15 | 4 designs pass stage 1 and the limits (6/4, 8/6, 8/6, 12/8); with 8 candidates only 1 did | final review, real `sample_candidates` |
| Same candidates for both coolings of one ratio and seed | equal ids, stage 1 and limits | final review |

No real run (real ratings) has been made: that is the smoke search, part 5.

Against the 10 to 15 % target: this step moves no physics number. It orders and records the search.

## Decisions

- 2026-11-29, builder: maps are shared across coolings only, not across ratios (the top speed is in the design, so ids and map hashes differ per ratio).
- 2026-11-29, builder: a resume refuses after a version bump (the run hash holds the srmapp and srmcore versions), so old and new results never mix.
- 2026-11-29, owner: the end spray is not implemented for the search for now; the specs have the jacket cooling only. A second cooling is one more entry in `coolings` once the owner sets the spray inlet temperature and flow (the flow can be computed from heat).
- 2026-11-29, builder: smoke spec uses 12 candidates (8 gave one design).

## Open after this step

- Smoke search (part 5), then the full search (part 6): Tracker rows "smoke search" and "bike motor search".
- Iron-loss factor at high power and the coarse current-limit grid, before part 6 (Tracker).
- Loss-only search with the thermal rating on the finalists only; export of a winner as a setup file; a web tab for the search (owner has not yet decided on the tab). Tracker rows to add.
- Ctrl-C with several workers ends with a traceback and exit 130 (safe: no line written, lock released); `systemctl --user stop` is the documented stop.
- Deferred review notes: an empty report prints no header, in-progress columns are not flagged, one test imports a helper from another test file.

## Evidence

- PR #49: CI green on the head aefb3b7 (fast suite 3.12 and 3.14 in four parts, web).
- Each of five tasks had one review (spec and quality); Task 2 had one fix round (a double subtraction in `summary_line`); the final whole-branch review found the 8-candidate smoke spec and two doc points, fixed in one wave.
