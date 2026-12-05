# Bike search: run guide

`srmapp.bike_search` runs the bike search for several wheel-to-motor ratios, seeds and coolings, and writes one line per design. Spec files: `examples/bike_search_smoke.json` (part 5: 1 run key, 30 candidates, 6 shortlisted, 2 finalists) and `examples/bike_search.json` (part 6: 6 run keys). Both specs have one cooling (`jacket`) for now. A second cooling is one more entry in `coolings`, once the owner sets the end spray values.

## Run key

One run key is (ratio, cooling, seed). The ratio sets the top speed (wheel rpm x ratio), the base speed and the peak torque. The other requirements come from the spec. A run key gives one search.

## Output

`OUT_DIR/search.jsonl` holds one JSON line per evaluated design, one line per rated finalist and one summary line per finished run key. The fields are in `design_line` and `summary_line` (`src/srmapp/bike_search.py`). `OUT_DIR/setups/` holds the setup files of the finalists and the winner (see Loss-only mode).

## Loss-only mode

Both example specs set `"loss_only": true`. The search then does not rate each design. A loss-only design took 578 to 1115 s (median 768 s) in the smoke run. A rated design took 3298 s on the 8/6 case, and the smoke finalist 10 889 s.

- It ranks designs by EM peak kW/kg: the lowest envelope power from the base speed up, divided by the mass. This is air-gap power. It has no iron, windage or friction loss, so it reads above the shaft rating: on the 8/6 screening case the shaft rating is 10.1 to 11.8 % below the air-gap rating, both in the rated set. The smoke finalist shows 1.44 times (EM peak 1.58, rated peak 1.10 kW/kg). Both values come from the rated line on the same winding (42 turns x 1 path); the gap is the rated set (high iron factor, torque factor, high mechanical loss) in a rating that ended infeasible (no stroke at 6630 rpm). The loss proxy and the ranking used another winding (93 turns x 2 paths; EM peak 1.51 on the design line). The nominal peak was 1.56 kW/kg against the EM peak 1.58 kW/kg. The smoke run was made before the proxy winding was matched to the first winding the rating tries; it was not re-run (a finalist rating takes 3 h).
- It also reports a heat proxy: the loss in W/kg at the required continuous shaft torque, at the worst speed from the base speed up. It is a loss, not a temperature. It only breaks ties between designs with equal EM peak. It never removes a design.
- A design with no stroke at the continuous torque is infeasible and is never a finalist.
- After each ratio, the top `finalists` designs (default 5, 1 to 10) per cooling are rated with the same path as the web Evaluate. Only these carry rated numbers. A finalist that fails the rated check keeps its rated numbers for the report.
- The winner is chosen from the rated finalists of the (ratio, cooling) group by the normal winner rule (lightest rated feasible design). Until a finalist is rated, the report shows `FINALISTS_PENDING`.
- `finalists` is not part of the run hash. A higher value on resume rates the extra designs. A lower value keeps the lines already written.

Setup files: `run` writes them after each ratio, and `python -m srmapp.bike_search export SPEC OUT_DIR` writes them again from `search.jsonl` (no solve). They are in `OUT_DIR/setups/`:

- `r<ratio>-<cooling>-<rank>-<id>.srm-setup.json`, one per rated finalist (rank 1 is the best EM peak).
- `r<ratio>-<cooling>-winner.srm-setup.json`, the winner.

To open one in the web app: use Import setup file, then press Evaluate. The winding is `auto` and the limits are unset, so the result is the same as the finalist line.

The heat proxy comes from the winding the rating tries first (the EM-best winding, with windings below the rated torque factor last). The rating can still pick another winding, so the proxy only ranks. DC copper in the proxy is at the hot-spot limit temperature (its upper end); skin and proximity loss scale as 1/rho, so at that temperature they are at their low end.

## Maps and cooling

Coolings share maps (the cooling changes only the rating). The ratios do not share maps. The coolings of one design set run back to back, so a second cooling reads the maps from the cache. The example specs have one cooling.

## Stack solve

With `"stack_solve": true` in `settings` (both example specs), the search does not sample the stack length. Each candidate starts at the top of the range, the shorter of 1.2 x outer diameter and the length limit less both end windings. The search then finds the shortest stack whose best winding gives at least the stack target on the restacked map. The search reuses the one map for every stack step, so the search itself costs winding scans only. The finalist rating rebuilds the map: the rated design carries the solved stack, the map hash covers the stack length, so each finalist is a cache miss and gets a new screening map (about 430 s budget; estimate). The numbers equal the restack, because the solver works per unit depth.

The target is max(margin, 1.10) x (1 + `rated_allowance`). With the defaults it is 1.10 x 1.12 = 1.232. The rated set asks 1.10 times the required torque. The 12 % covers the loss torque, which cuts the rated shaft torque by 10 to 12 %. Set `rated_allowance` in `settings` to change it.

The solve brackets the stack and takes log-secant steps. It stops at 2 % of the stack, or after 6 scans. It never returns a stack that missed the target. If the top stack misses, the design runs there and a note says so. The finalist rule does not change: a finalist that fails the rated check is skipped, and the next one is rated. Decisions: `docs/bike-v1-gates-results.md`, "Stack solve".

Open items:

- The stack is sized for the best winding, but the loss proxy and the rated checks take the windings in `_torque_first` order (at or above 1 + `TORQUE_FLOOR`, at most 4). At the solved stack often only the top winding reaches 1.232, so the first windings tried may sit at 1.10 to 1.2 and the loss torque can fail them with `NO_STROKE`. The smoke re-run records the rated winding's worst ratio against 1.232. If it bites, `_torque_first` could take the stack target as its threshold in stack mode (later change).
- Stage 1 compares the iron mass at the top stack with `max_mass_kg`, so in stack mode it can drop a lamination that would pass at its solved stack. The bike specs set no `max_mass_kg`, so this is latent.

## Time

Without `loss_only`, one rated design takes about an hour (the 8/6 screening rating took 3298 s). A run key rates up to 12 designs (part 6), so part 6 takes days. In loss-only mode only the finalists are rated: up to `finalists` per ratio and cooling (5 for part 6, 2 for part 5). With the stack solve, a design takes about 25 min more in density mode (3 to 4 winding scans of about 7 min; estimate, not measured), plus a new screening map for each rated finalist (about 430 s; estimate). The smoke search with the stack solve (30 candidates, one ratio, 6 designs evaluated, 2 finalists rated) took 7 h 10 min measured: design evaluations 600 to 3274 s each (7453 s in all), the two finalist ratings 8415 s and 9927 s (about 2.3 and 2.8 h), memory peak 16.6 GB. Before the stack solve the same run took 4.4 h with 1 finalist rated. Memory was the limit before srmapp 0.15.1 (one rating reached 24 GB and 15.6 GB swap). Since 0.15.1 the whole rating of a finalist peaks at about 1 GB RSS (967 MB, 365 strokes). The whole evaluation (cached map, winding scan and rating, every stroke cached) took 2853 s; a fresh rating still takes about 3 h of solves. Rate the finalists one at a time; do not start two units on one cache. Numbers: `docs/r5-thermal-results.md`, section "Rating memory (srmapp 0.15.1)".

Output folders written by srmapp 0.15.1 cannot be resumed with 0.16.0: the settings repr and the version changed the run hash. srmapp 0.17.0 also changes the run hash (resume of a 0.16.0 folder is refused). Start a new folder.

A changed seed list needs a new output folder. The run hash does not cover the seeds, and an added seed re-ranks the finalists. `report --spec SPEC` shows a column with fewer rated lines than `finalists` as pending ("N of M finalists rated"); `export` refuses a `search.jsonl` written with another spec.

## Before part 6

- Open: the iron-loss factor at high power, and the current-limit grid.
- Open: the start cost of the 8-worker pool that each stroke cache miss spawns (about 300 per rating) is not measured. Measure it with the probe's sample times on a run with an empty stroke cache against `--workers 1`. No finalist pool or speed pool is built.

## Launch

From the repository root. The cache directory must be on /home, not under /tmp.

```bash
systemd-run --user --unit=bike-smoke --collect -p WorkingDirectory=$PWD -p KillMode=mixed \
  -p TimeoutStopSec=600 -p SuccessExitStatus=143 -p MemoryHigh=20G -p MemoryMax=24G -p MemorySwapMax=4G -p OOMPolicy=stop --setenv=PYTHONPATH=src \
  .venv/bin/python -u -m srmapp.bike_search run examples/bike_search_smoke.json runs/bike-smoke --cache-dir cache-search
journalctl --user -u bike-smoke -f           # watch
systemctl --user stop bike-smoke             # stop
.venv/bin/python -m srmapp.bike_search report runs/bike-smoke
.venv/bin/python -m srmapp.bike_search export examples/bike_search_smoke.json runs/bike-smoke   # rewrite setups/
```

Memory settings:

- `MemoryHigh=20G` slows the unit and takes back page cache first. The npz stroke cache fills page cache; it is reclaimable.
- `MemoryMax=24G` is the last limit.
- `MemorySwapMax=4G` makes a job that does not fit fail in minutes, not after hours of swapping.
- `OOMPolicy=stop` ends the unit cleanly on an OOM kill, so the run can be started again.

A stop (exit 143) is a normal exit. `KillMode=mixed` sends SIGTERM to the main process only, so it cancels the pool itself. Part 6 is the same with `--unit=bike-search`, `examples/bike_search.json` and `runs/bike-search`.

## Strokes and disk

The search deletes the stroke files (`<cache_dir>/strokes/*.npz`) that each unit made, once its lines are written. A unit is one search run (after its summary line) or one finalist rating (after its rated or interrupted line). Only files that were not there before the unit are deleted. The list from before is kept in `OUT_DIR/strokes-before.json`, so a stopped item that is run again still deletes its files. Maps and rating results stay. The Thermal tab keeps its temperature fields. The Losses and Field views of a pruned finalist solve its strokes again. Add `--keep-strokes` to keep every file.

Use a cache directory that no other search and not the web app uses. Pruning deletes every new stroke file in the folder during the unit, so a second user of the folder can lose files it still needs. The web app serves `cache-bike`; the search uses `cache-search`.

A finalist rating writes 510 to about 825 strokes of 31 to 51 MB (26 to 42 GB). With pruning the disk peak is about one search run plus one finalist.

Before each search run and each finalist, the search checks the free space on the cache disk. Below 60 GB it stops with `stopped: <N> GB free on <cache_dir>, below 60 GB; free space and run again to resume` and exit code 1. Free space and run the same line again to resume.

## Resume

Run the same line again. Finished designs and run keys are skipped. An OOM stop (unit result `oom-kill`) and a normal stop resume the same way.

A finalist whose rating ends with `WorkerCrashed`, `BrokenProcessPool` or `MemoryError` (`TRANSIENT_STATUSES`) gets an `interrupted` line and is rated again on the next run, at most 3 attempts (`MAX_RATING_ATTEMPTS`). The third attempt writes a failed rated line. A kill of the main process writes nothing; that finalist is rated again on every restart.

## Changed spec

A changed spec, or a new srmapp or srmcore version, needs a new output directory (the run hash changes). Do not commit `runs/` or the cache.
