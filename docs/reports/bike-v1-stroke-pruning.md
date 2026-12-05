# Bike v1: stroke pruning and low-disk stop

Merged 2026-12-05, PR #56 (merge commit 017c394; CI 9 checks green). Versions after the merge: srmapp 0.18.1 (srmcore, srmweb and `web/` unchanged).
Detailed results `docs/bike-v1-gates-results.md`. Guide `docs/bike-search.md`.

## Goal

Let the full bike search (3 ratios x 5 finalists = 15 ratings) run on the disk it has. Without a fix it would write 390 to 630 GB of stroke files (26 to 42 GB per finalist) against about 258 GB free.

## What shipped

- `srmapp.bike_search` deletes the stroke files a step made after each search run's summary line and after each finalist's rated or interrupted line. It deletes only `*.npz` directly in `<cache_dir>/strokes/` that were not there before the step.
- The before-list is kept in `OUT_DIR/strokes-before.json` with its cache dir. A stopped and resumed step still prunes, a step that died after its line is pruned at the next start, and a list for another cache dir is ignored.
- `--keep-strokes` turns pruning off.
- Before each search run and each finalist, the search stops when the cache disk has under 60 GB free (message, exit 1; it resumes when run again).
- The guide now uses its own cache folder `cache-search`; the web app serves `cache-bike`.

## Results

| Check or measurement | Value | Where measured |
| --- | --- | --- |
| Bike search tests | 69 passed (11 new) | `tests/app/test_app_bike_search.py` |
| Peak disk, planned | about 110 GB (one search run, about 70 GB at most, plus one finalist) | design figure, not measured |
| Disk use of a full search | not measured | open |

Kept after pruning: rating results, maps and the Thermal tab temperature fields. The Losses and Field views of a pruned finalist re-solve their strokes.

Against the owner's 10 to 15 % target: this step changes no model number. EM is 15 % (La, psi_max) and 19.2 % (peak torque) against measured motors, above the target.

## Decisions

- 2026-12-05, builder: prune per step, not at the end (the disk would fill before the first finalist ends).
- 2026-12-05, builder: the low-disk stop is 60 GB free (room for one finalist's strokes of up to 42 GB).

## Open after this step

- The owner says "go" for the full bike search (ratios 8, 12 and 15); tracker row "Full bike search (ratios 8, 12, 15)".
- Actual disk use of a full search is not measured.

## Evidence

CI: 9 checks green on PR #56. Task review found that a stopped step's strokes were never deleted (fixed in f4254c8). Final review found that the guide's search command used the web app's cache folder (fixed in ecfa08b) and two edge cases (fixed).
