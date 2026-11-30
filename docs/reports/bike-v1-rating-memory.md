# Bike v1: rating memory fix

Merged 2026-11-30, PR #52. Versions after the merge: srmapp 0.15.1 (srmcore 0.8.0, srmweb 0.12.4 and `web/` 0.12.0 unchanged).
Plan `docs/superpowers/plans/2026-11-30-rating-memory.md`. Research note `docs/research/rating-memory-and-workers.md`. Results `docs/r5-thermal-results.md` (section "Rating memory (srmapp 0.15.1)").

## Goal

Tracker row "Finalist rating needs 24 GB and 3 h": a finalist rating of the full bike search must hold a few GB, not 30 GB, with every rating number unchanged, and a memory kill must not lose a finalist.

## What shipped

- The held stroke of a rating keeps no fields (`ThermalContext.stroke`); about 100 MB per stroke drops to about 0.5 MB.
- Wire mode: skin and proximity copper loss are computed when the stroke is made and held (`StrokeLoss.ac_parts`, `stroke_ac_parts`).
- `rate_finalists`: `WorkerCrashed`, `BrokenProcessPool` and `MemoryError` write an `interrupted` line; the finalist is rated again on resume, at most 3 attempts.
- `examples/rating_memory_probe.py`: RSS and cgroup memory every N strokes. Service limits in `docs/bike-search.md`: `MemoryHigh=20G`, `MemoryMax=24G`, `MemorySwapMax=4G`, `OOMPolicy=stop`.

## Results

| Check or measurement | Value | Where measured |
| --- | --- | --- |
| Memory before the fix | about 100 MB per stroke from stroke 50 to 140; anonymous memory 12.3 GB, peak RSS 12.7 GB at 150 strokes (a whole rating has 365) | LattePanda, finalist e09b86041e59, cached strokes, `docs/validation/rating_memory_before.json` |
| Memory after the fix | whole evaluation peak RSS 967 MB, slope 0.82 MB per stroke, anonymous memory at most 561 MB, swap 0 | same, `rating_memory_after.json` |
| Rated numbers | the four kW/kg values and the winding equal the recorded rated line exactly | same |
| Wire mode | every difference 0.0 over 215 strokes (`rating_compare.py`) | `rating_memory_wire_*.json` |
| Tests | 633 app, 1417 non-app, 2 slow thermal pass; CI 9 jobs green | LattePanda, CI |

Against the 10 to 15 % target: this step changes no model number (they are equal bit for bit), so the accuracy is unchanged.

## Decisions

- 2026-11-30, builder: drop the whole `fields` of a held stroke, not only the B arrays (about 5 MB more per stroke).
- 2026-11-30, builder: wire mode computes the AC loss at stroke time; keeping B would hold 9 GB for 300 strokes.
- 2026-11-30, builder: sequential finalists, no finalist pool; `OOMPolicy=stop`.
- 2026-11-30, controller: the first before run (40 strokes) measured only 2.5 MB per stroke, because the first strokes of this rating have no trace; it was repeated with 150 strokes.

## Open after this step

- The start cost of the 8-worker pool that each stroke cache miss spawns is not measured (tracker).
- A kill of the main process leaves no attempt count; that finalist is rated again on each restart.
- The full search is not started; a fresh finalist rating still takes about 3 h of solves.

## Evidence

CI on PR #52: 9 jobs pass. Reviews: per-task reviews of Tasks 1 to 5, a final whole-branch review, one docs fix wave. Probe records in `docs/validation/rating_memory_*.json`.
