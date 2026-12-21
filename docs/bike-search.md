# Bike search: run guide

The bike search runs as a study in the web app (`srmweb`), on its own lane beside the Evaluate and Search jobs. A study runs the ratios, seeds and coolings of a spec and writes one line per design. The Generate page starts one. `python -m srmapp.bike_search` is a client of the same web API (see CLI). Spec files: `examples/bike_search_smoke.json` (1 run key, 30 candidates, 6 shortlisted, 2 finalists) and `examples/bike_search.json` (6 run keys). Both specs have three coolings (`jacket`, `spray_nozzle`, `spray_shaft`). The Generate page offers every cooling of the bike preset as a tick box, all ticked, and the study rates each ticked cooling in the spec's order; at least one must be ticked.

## Run key

One run key is (ratio, cooling, seed). The ratio sets the top speed (wheel rpm x ratio), the base speed and the peak torque. The other requirements come from the spec. A run key gives one search, but the loss-only search runs once per (ratio, seed), under the first cooling of the spec: the later coolings get the same design lines, copied with their own key fields, cooling note and binding and marked `shared_from`, and only the finalist ratings run per cooling.

## Output

Each study has a folder under `SRMWEB_STUDY_DIR` (default `studies/` beside the database). `search.jsonl` there holds one JSON line per evaluated design, one line per rated finalist and one summary line per finished run key. The fields are in `design_line` and `summary_line` (`src/srmapp/study.py`). A design line also carries `binding` (the limit closest to failing on a feasible design, or the reason an infeasible one failed: the four limit rules for torque, power and thermal headroom over 20 K, then OD, length and mass), `thermal_rpm`, `length_m` and `margin`. The study page and the CLI read these lines; setup files are made on request (see Loss-only mode).

## Loss-only mode

Both example specs set `"loss_only": true`. The search then does not rate each design. A loss-only design took 578 to 1115 s (median 768 s) in the smoke run. A rated design took 3298 s on the 8/6 case, and the smoke finalist 10 889 s.

- It ranks designs by EM peak kW/kg: the lowest envelope power from the base speed up, divided by the mass. This is air-gap power. It has no iron, windage or friction loss, so it reads above the shaft rating: on the 8/6 screening case the shaft rating is 10.1 to 11.8 % below the air-gap rating, both in the rated set. The smoke finalist shows 1.44 times (EM peak 1.58, rated peak 1.10 kW/kg). Both values come from the rated line on the same winding (42 turns x 1 path); the gap is the rated set (high iron factor, torque factor, high mechanical loss) in a rating that ended infeasible (no stroke at 6630 rpm). The loss proxy and the ranking used another winding (93 turns x 2 paths; EM peak 1.51 on the design line). The nominal peak was 1.56 kW/kg against the EM peak 1.58 kW/kg. The smoke run was made before the proxy winding was matched to the first winding the rating tries; it was not re-run (a finalist rating takes 3 h).
- It also reports a heat proxy: the loss in W/kg at the required continuous shaft torque, at the worst speed from the base speed up. It is a loss, not a temperature. It only breaks ties between designs with equal EM peak. It never removes a design.
- A design with no stroke at the continuous torque is infeasible and is never a finalist.
- After each ratio, the top `finalists` designs (default 5, 1 to 10) per cooling are rated with the same path as the web Evaluate. Only these carry rated numbers. A finalist that fails the rated check keeps its rated numbers for the report.
- The winner is chosen from the rated finalists of the (ratio, cooling) group by the normal winner rule (lightest rated feasible design). Until a finalist is rated, the report shows `FINALISTS_PENDING`.
- `finalists` is not part of the run hash. A higher value on resume rates the extra designs. A lower value keeps the lines already written.

Setup files: the design sheet on the study page, the "Open as cases" button and `python -m srmapp.bike_search export STUDY_ID OUT_DIR` make them from `search.jsonl` (no solve). The export names them:

- `r<ratio>-<cooling>-<rank>-<id>.srm-setup.json`, one per rated finalist (rank 1 is the best EM peak).
- `r<ratio>-<cooling>-winner.srm-setup.json`, the winner.

Importing a setup creates a draft. Since [PR #74](reports/study-setup-limits.md),
study exports and cases carry the non-default winding limits. They still use
`auto`. Evaluate can choose a different winding. Compare turns, paths, current
limit, material, duty and conduction mode before using a result as a replay.
See the [three winding records](reviews/2026-12-20-recovery-review.md).

The heat proxy comes from the winding the rating tries first (the EM-best winding, with windings below the rated torque factor last). The rating can still pick another winding, so the proxy only ranks. DC copper in the proxy is at the hot-spot limit temperature (its upper end); skin and proximity loss scale as 1/rho, so at that temperature they are at their low end.

## Maps and cooling

Coolings share the search and the maps (the cooling changes only the rating). The ratios do not share maps. The coolings of one design set run back to back, so a second cooling reads the maps from the cache. The example specs have three: `jacket`, `spray_nozzle` and `spray_shaft`. The two spray coolings have no jacket (spray only) and carry a note saying so.

## Boost

The example specs set `peak_duration_s` 10 and a boost of 40 kW at 355 V for 10 s (355 V is an estimate). Boost is an output, not a constraint: each rated design gets a boost power at the boost bus voltage and duration, and the report row shows it with the limit that binds (heat, current or voltage). A boost problem never makes a design infeasible. Density-mode windings carry the device peak current, so a design's peak is not capped at the 20 A/mm² density. Compare designs across coolings by rated kW/kg and boost kW/kg; the cooling note on a spray-only design says there is no jacket.

## Stack solve

With `"stack_solve": true` in `settings` (both example specs), the search does not sample the stack length. Each candidate starts at the top of the range: the shortest of 1.2 x outer diameter, the length limit less both end windings, and the longest stack that passes the shaft bending check (srmapp 0.25.0 and later). The search then finds the shortest stack whose best winding gives at least the stack target on the restacked map. The search reuses the one map for every stack step, so the search itself costs winding scans only. The finalist rating rebuilds the map: the rated design carries the solved stack, the map hash covers the stack length, so each finalist is a cache miss and gets a new screening map (about 430 s budget; estimate). The numbers equal the restack, because the solver works per unit depth.

The target is max(margin, 1.10) x (1 + `rated_allowance`). With the defaults it is 1.10 x 1.12 = 1.232. The margin slider on the Generate page sets the stack target only (`SearchSettings.stack_target_override`). Feasibility keeps the material's resolved margin (1.05 for 10JNEX900), and a study refuses a margin below it. The rated set asks 1.10 times the required torque. The 12 % covers the loss torque, which cuts the rated shaft torque by 10 to 12 %. Set `rated_allowance` in `settings` to change it.

The solve brackets the stack and takes log-secant steps. It stops at 2 % of the stack, or after 6 scans. It never returns a stack that missed the target. If the top stack misses, the design runs there and a note says so. The finalist rule does not change: a finalist that fails the rated check is skipped, and the next one is rated. Decisions: `docs/bike-v1-gates-results.md`, "Stack solve".

Open items:

- The stack is sized for the best winding, but the loss proxy and the rated checks take the windings in `_torque_first` order (at or above 1 + `TORQUE_FLOOR`, at most 4). At the solved stack often only the top winding reaches 1.232, so the first windings tried may sit at 1.10 to 1.2 and the loss torque can fail them with `NO_STROKE`. The smoke re-run records the rated winding's worst ratio against 1.232. If it bites, `_torque_first` could take the stack target as its threshold in stack mode (later change).
- Stage 1 compares the iron mass at the top stack with `max_mass_kg`, so in stack mode it can drop a lamination that would pass at its solved stack. The bike specs set no `max_mass_kg`, so this is latent.

## Time

Without `loss_only`, one rated design takes about an hour (the 8/6 screening rating took 3298 s). A run key rates up to 12 designs (part 6), so part 6 takes days. In loss-only mode only the finalists are rated: up to `finalists` per ratio and cooling (5 for part 6, 2 for part 5). With the stack solve, a design takes about 25 min more in density mode (3 to 4 winding scans of about 7 min; estimate, not measured), plus a new screening map for each rated finalist (about 430 s; estimate). The smoke search with the stack solve (30 candidates, one ratio, 6 designs evaluated, 2 finalists rated) took 7 h 10 min measured: design evaluations 600 to 3274 s each (7453 s in all), the two finalist ratings 8415 s and 9927 s (about 2.3 and 2.8 h), memory peak 16.6 GB. Before the stack solve the same run took 4.4 h with 1 finalist rated. Memory was the limit before srmapp 0.15.1 (one rating reached 24 GB and 15.6 GB swap). Since 0.15.1 the whole rating of a finalist peaks at about 1 GB RSS (967 MB, 365 strokes). The whole evaluation (cached map, winding scan and rating, every stroke cached) took 2853 s; a fresh rating still takes about 3 h of solves. Rate the finalists one at a time. Numbers: `docs/r5-thermal-results.md`, section "Rating memory (srmapp 0.15.1)".

Output folders written by srmapp 0.15.1 cannot be resumed with 0.16.0: the settings repr and the version changed the run hash. srmapp 0.17.0 also changes the run hash (resume of a 0.16.0 folder is refused). Start a new study.

A changed seed list needs a new study. The run hash does not cover the seeds, and an added seed re-ranks the finalists. `report` shows a column with fewer rated lines than `finalists` as pending ("N of M finalists rated").

## Before part 6

- Open: the iron-loss factor at high power, and the current-limit grid.
- Open: the start cost of the 8-worker pool that each stroke cache miss spawns (about 300 per rating) is not measured. Measure it with the probe's sample times on a run with an empty stroke cache against `--workers 1`. No finalist pool or speed pool is built.

## Run a study

Open the Generate page, set the requirements and Start. The form takes a margin (the slider minimum is the preset's resolved margin), the ratios, seeds, pole sets and mesh. The Studies page lists every study and the study page shows progress (design and finalist counts, an ETA), a gallery, plots and the design sheet. The ETA reads about 3 h high for now (it counts a full set of finalists for each ratio).

The web app must run with at least 2 workers (`SRMWEB_WORKERS`). It refuses to start below that, because two lanes in one process would mix designs in a one-worker pool.

A study shares the machine with the web app. The service (`srm-web.service`) carries the memory limits (`MemoryHigh=20G`, `MemoryMax=24G`, `MemorySwapMax=4G`, `OOMPolicy=stop`). `MemoryHigh` slows the unit and takes back page cache first. The npz stroke cache fills page cache, which is reclaimable. The Server page (`/server`, `GET /api/monitor`) shows memory (anonymous and page cache apart), disk, lanes and sibling units. One OOM kill stops the whole web app, studies included.

## Magnetic-only studies

Use Generate with `rate=false` and an explicit RMS current-density cap.
The form accepts A/mm² and the API takes A/m². The earlier bike studies
used 20 A/mm², or `2e7` A/m². The search skips thermal rating and spreads
unrated finalists across the four-goal Pareto front. There is no rated winner.

The magnetic goals scale an envelope by a coupling correction. A stack can
borrow the correction of a nearby stack. Check the actual winding and
the stack's own strokes at both speeds before making a shaft-power claim.
See [the full-mesh comparison](reviews/2026-12-20-recovery-review.md).

## Single pulse

Since srmapp 0.24.0 a magnetic-only study can ask for single pulses only (`goals.single_pulse`, the Generate form's "Single pulse only" switch, on for the Bike preset). Every stroke the search chooses then has its flux back near zero before the same phase turns on again: the winding scan, the stack solve and sweep, and the uncoupled goal strokes. The coupled passes are not restricted, and an unsettled coupled stroke still makes the stack infeasible. A rated study refuses the switch, because the rating keeps continuous conduction. The bike spec's `single_pulse` key sets the form's default only; the CLI `run` makes a rated study and does not use it. Design lines carry `phases_on_base` and `phases_on_top`, the mean number of phases above 10 % of the winding current limit over one rotor pole pitch of the uncoupled stroke (a report, not a limit). The plan is `docs/superpowers/plans/2026-12-15-single-pulse-search.md`.

## CLI

The CLI is an HTTP client of the web app. Run it from the repository root.

```bash
.venv/bin/python -m srmapp.bike_search run examples/bike_search_smoke.json [--name NAME]   # start a study and follow it
.venv/bin/python -m srmapp.bike_search report STUDY_ID                    # winner per ratio and cooling
.venv/bin/python -m srmapp.bike_search export STUDY_ID OUT_DIR            # finalists and winners as setup files
.venv/bin/python -m srmapp.bike_search backfill STUDY_ID                  # update old lines from matching cached maps
.venv/bin/python -m srmapp.bike_search import PATH [NAME] [--spec SPEC]   # import a finished bike search folder
```

The address comes from, in order: `--url`, `SRMWEB_URL`, `SRMWEB_HOST` and `SRMWEB_PORT` from the environment, the same two from `~/.srmweb.env` (the service's `EnvironmentFile`), else `127.0.0.1:8000`. The token comes from `~/.srmweb_token`. `run` follows the study until it ends and exits non-zero when the study fails or is cancelled. A dropped connection stops the CLI, not the study.

`import` reads a folder that the old direct run wrote (`search.jsonl`). The web app accepts it only from its own machine. An imported study cannot be resumed. `runs/bike-full` was imported this way (72 designs, 17 feasible, 10 rated).

## Strokes and disk

A study deletes the stroke files that each unit made, once its lines are written. A unit is one search run (after its summary line) or one finalist rating (after its rated or interrupted line). Only files that were not there before the unit are deleted, and the list from before is kept in the study folder, so a stopped item that is run again still deletes its files. Maps and rating results stay. The Thermal tab keeps its temperature fields. The Losses and Field views of a pruned finalist solve their strokes again.

A study uses its own cache directory, `SRMWEB_STUDY_CACHE` (default `<SRMWEB_CACHE_DIR>-studies`), not the web app's. Pruning deletes every new stroke file in the folder during the unit, so a second user of the folder could lose files it still needs. The cache directory must not be under /tmp. The Settings page clears it (`DELETE /api/settings/study-cache`).

A finalist rating writes 510 to about 825 strokes of 31 to 51 MB (26 to 42 GB). With pruning the disk peak is about one search run plus one finalist.

Before each search run and each finalist, the study checks the free space on the cache disk. Below 60 GB it stops with `stopped: <N> GB free on <cache_dir>, below 60 GB; free space and run again to resume`. Free space and press Resume (or run `run` again).

## Resume

Resume a study from its page. Finished designs and run keys are skipped. An OOM stop and a normal stop resume the same way.

A finalist whose rating ends with `WorkerCrashed`, `BrokenProcessPool` or `MemoryError` (`TRANSIENT_STATUSES`) gets an `interrupted` line and is rated again on resume, at most 3 attempts (`MAX_RATING_ATTEMPTS`). The third attempt writes a failed rated line. A kill of the main process writes nothing, so that finalist is rated again on every restart. When the web app restarts, a running study is marked interrupted.

## Changed spec

A changed spec, or a new srmapp or srmcore version, changes the run hash, so the study cannot resume. Start a new study. Do not commit `studies/` or the caches.
