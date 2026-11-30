# Rating memory and workers in the bike search

Date: 2026-11-30. Code at main `2da68ad` (srmapp 0.15.0). Read-only study; no code was changed and no solve was run.

## Question

One finalist rating in the bike smoke run (`bike-smoke-loss2`, design `e09b86041e59`, 8/6 screening, stack 123 mm, 21.0 kg) took 10 889 s. The unit hit its 24G `MemoryMax` and swapped 15.6G. Where does the memory go, are the workers involved, what do the systemd limits do, and how should the full search run?

## Short answer

1. The rating keeps the full B fields of every stroke it solves in `ThermalContext.strokes`: about 101 MB of float64 per stroke, never freed until the rating ends.
2. This rating solved 309 new strokes, so about 31 GB of anonymous memory. That is more than `MemoryMax=24G`, so the kernel swapped it out (15.6G swap peak). Page cache of the npz files is a small part.
3. After `stroke_losses`, the rating reads only the per-element loss (`element_w`), `iron_w`, the angles and the pitch. In density mode (the bike specs) it never reads the B arrays again.
4. Smallest fix: strip the B arrays in `srmapp.thermal.ThermalContext.stroke`, as the code already does for `fields.a`. Memory then stays at a few GB per rating.
5. Run finalists strictly one after another. Use `MemoryHigh=20G`, `MemoryMax=24G`, `MemorySwapMax=4G`. Measure anon memory per stroke first (20 minutes).

## Findings

### 1. Where the memory goes

**What one stroke holds in memory (verified from code and one cache file).**

- `ThermalContext.stroke` stores `(trace, sl)` in `self.strokes[(rpm, torque)]` for the life of the context (`src/srmapp/thermal.py:296-315`). It drops only the node vectors: `fields=dataclasses.replace(sl.fields, a=None)` (`thermal.py:311`).
- `sl` is a `StrokeLoss` (`src/srmapp/losses.py:195-202`). It keeps `fields: StrokeFields` and the two `_Side` objects.
- `StrokeFields` (`src/srmcore/maps/stroke.py:49-60`) holds `stator.b` (n_t, n_stator_iron, 2), `rotor.b` (n_t x pitches, n_rotor_iron, 2) and `b_coil` (n_t, n_coil, 2), all float64.
- `iron_waveforms` extends the rotor B over `rotor_pitches` pitches (`stroke.py:265-282`). For the 8/6 that is 6 pitches (`tests/maps/test_stroke.py:49-51`).
- One cache file of this run (`cache-bike/strokes/*.npz`, read with the npy headers only) holds `stator` (60, 25056, 2), `coil` (60, 32320, 2) and `rotor` (60, 7934, 2), all float64. Uncompressed 62.7 MB, compressed 59.7 MB. `savez_compressed` gains only 5 %.

| Array held per stroke | Shape | MB |
|---|---|---|
| `fields.stator.b` | (60, 25056, 2) | 24.1 |
| `fields.rotor.b` | (360, 7934, 2) | 45.7 |
| `fields.b_coil` | (60, 32320, 2) | 31.0 |
| `_Side` arrays (`he_mass`, `element_w`, both sides) | about 33 000 x 2 | 0.5 |
| Total | | about 101 |

So one stroke holds about 1.7 times its npz size in memory, because the rotor block is stored over 1 pitch on disk and over 6 pitches in memory.

**What the rating reads after the stroke is made (verified).**

- `shaft_top` and `covering_stroke` read `sl.iron_w` and the trace (`thermal.py:339-384`).
- `_heat` calls `point_heat` (`src/srmapp/thermal_load.py:34-56`). It reads `stroke.sides[*].element_w`. Only in wire mode does it also read `fields.angles`, `fields.stator.pitch` and `fields.b_coil` for the skin and proximity loss.
- The bike specs give no `wires` (`examples/bike_search.json`, `examples/bike_search_smoke.json`), so `Requirements.wire_mode` is false (`src/srmapp/requirements.py:68-69`) and `b_coil` is not read either.
- No other module reads `ctx.strokes` (grep over `src/srmapp` and `src/srmweb`). `Rating.n_strokes` only counts the entries (`thermal.py:657`).

So about 100 MB of the 101 MB per stroke is dead weight in a density-mode rating.

**Other objects (verified from code, sizes inferred).**

- `self.warm` keeps the node vectors of the newest `WARM_KEEP` = 6 strokes (`thermal.py:200, 310`). Each is (60, n_nodes) float64. At about 40 000 nodes that is about 19 MB each, about 115 MB in all. Bounded.
- `self.cache` keeps one coefficient set and one thermal `Network` per (speed, row set) (`thermal.py:289-294`). That is about 6 speeds x 12 row sets. Each is per-element arrays of the thermal domain, a few MB. Bounded.
- `ThermalSolver` objects (with their sparse LU) are made per `rate_speed` call and per budget-share solve and dropped after (`thermal.py:123, 331, 602`). Not held.
- `rate_context` keeps the steady and peak temperature fields of the rated set (`kept`, `thermal.py:581`). Small.
- On a cache miss, `_raw_fields` stacks B over all triangles and A for 60 angles (`stroke.py:179-193`). This is about 100 to 200 MB for a short time.

**Growth with the stroke count (verified).** The held memory grows by about 101 MB per distinct (speed, torque ask). Nothing is evicted.

**How many strokes a rating asks for.**

- Rating speeds: the base speed plus `linspace(max/6, max, 6)` (`thermal.py:233-236`). In this run the base speed (6630 r/min) is one of the six, so 6 speeds.
- Per speed, `shaft_top` asks 1 stroke at the EM top. Both row sets share it, because the key is (rpm, torque) (`thermal.py:296-298, 589`).
- Per (speed, row set), `rate_speed` (`thermal.py:116-193`) asks for loads at: the envelope, at most `MAX_EVALS - 2` = 10 Illinois steps for the continuous torque, the start torque, the envelope again (transient), the continuous torque (transient), and at most 10 Illinois steps for the peak. A torque asked twice is a cache hit. So at most about 23 distinct torques.
- Each load calls `covering_stroke`, which asks at most `DRAG_MAX_STROKES` = 6 strokes (`thermal.py:353-384`).
- Budget shares (`thermal.py:596-614`): the base and 8 rows at the rated continuous torque. Only rows that change the ask make new strokes: `iron` (iron factor), `em_torque` (torque factor) and `mechanical_loss` (drag). So about 4 sets of at most 6 strokes per speed.
- Worst case: 6 speeds x (2 x 23 x 6 + 4 x 6 + 1) = about 1800 strokes, about 180 GB. This is a bound, not a likely count.
- Typical (inferred): about 13 torques per row set x about 2 strokes each, x 2 row sets, plus shares, gives about 50 per speed and about 300 per rating. This run wrote 309 new npz files between the end of the search (06:41:52) and the end of the rating (09:43:21) (`find -newermt`). That matches.

**The sequence in this rating (verified from code and the run line).** `evaluate_design` passes `rate_failed=True` (`src/srmapp/case.py:104`). The run line says no winding held, after 4 of 18 windings were checked. So `evaluate_stage2` (`src/srmapp/evaluate.py:244-272`) made 4 contexts for the 4 checks, then a fresh context for the first winding, a nominal check, and a full `rate_context`. Each old context is dropped when `ctx` is rebound. The last context holds the strokes of its own nominal check and the full rating. Strokes the earlier contexts already wrote come back from the npz cache and are held again.

**Comparison with the observation (inferred).**

- About 280 strokes x 101 MB = about 28 GB of anonymous memory in the main process at the end, plus about 1 to 2 GB of interpreter, NGSolve, meshes and maps.
- When the user looked (285 npz files), RSS was 17.6 GB. The rest of about 28 GB was in swap. The unit's swap peak was 15.6G and the memory peak hit the 24G limit.
- So the dominant term is the B arrays in `ThermalContext.strokes`. It grows linearly with the number of strokes.

### 2. Are workers involved

**Where `workers` goes (verified).**

- `rate_finalists` passes `--workers` (None when not given) to `evaluate_design` (`src/srmapp/bike_search.py:255-257`). It goes to `build_map`, the winding scan (`scan_workers=workers`, `case.py:102`) and the thermal context (`evaluate.py:230`).
- In the rating, `stroke_losses` passes it to `stroke_fields`, which uses `default_workers(workers, 60)` (`stroke.py:229-230`). With None that is half the logical CPUs: 8 on this machine (`src/srmcore/maps/pool.py:16-20`).
- `map_ordered` builds a new spawn `ProcessPoolExecutor` for each call (`pool.py:23-25`). So every stroke that misses the cache starts 8 fresh processes. Each imports numpy and NGSolve and gets the static mesh and design through `_init_worker` (`src/srmcore/maps/run.py:118-119`). The pool closes when the stroke's 60 solves are done.
- A cache hit loads the npz in the main process and starts no pool (`stroke.py:217-222`).

**What the main process does alone (verified from code).** `min_copper_stroke`, the iron loss (`waveform_loss` over 33 000 elements and up to 360 samples), the thermal steady and transient solves, and the network builds all run in the main process, single-threaded. That is the "about 90 % of one core" the user saw. The pool is alive only during the field solves of a cache miss.

**CPU (inferred).** The unit used 93 151 CPU s over 15 656 s wall, an average of 5.9 cores. The search part (05:22 to 06:41, maps and scans on 8 workers) used up to about 8 cores. The rating part then averaged about 4 to 5 cores: the pool busy during stroke solves, the main process alone in between. The split between search and rating CPU is not in the journal.

**Where the swap came from (inferred, strong).**

- The pool processes live for one stroke each and hold one mesh, one solver and one field at a time. Their memory is bounded (estimate: 0.3 to 0.5 GB each, 3 to 4 GB for 8). They do not grow over the rating.
- The main process grows by about 101 MB per stroke, to about 28 GB.
- Page cache: the run wrote about 18 GB of npz files. cgroup v2 charges page cache to the cgroup that first touches it (kernel doc, see section 3). These pages are clean after writeback, so the kernel can drop them without swap.
- So the anonymous memory of the main process alone (about 28 to 30 GB) is above `MemoryMax`. That is what forced 15.6G into swap. The 24G peak is not mostly file cache. File cache was the first thing reclaimed.
- Not verified: the anon/file split at the time. The unit is gone, so `memory.stat` of it cannot be read now. The kernel log has no OOM kill since 05:00 (`journalctl -k | grep -ci oom` gives 0).

### 3. systemd and cgroup v2 semantics

Sources: `systemd.resource-control(5)` and `systemd.service(5)` of systemd 259 on this machine, `systemd.kill(5)`, and the kernel doc `Documentation/admin-guide/cgroup-v2.rst` (https://docs.kernel.org/admin-guide/cgroup-v2.html).

| Setting | cgroup file | What it does |
|---|---|---|
| `MemoryMax=` | `memory.max` | Hard limit. "If memory usage cannot be contained under the limit, out-of-memory killer is invoked inside the unit." systemd recommends `MemoryHigh=` "as the main control mechanism" and `MemoryMax=` "as the last line of defense" (systemd.resource-control(5), MemoryMax=). |
| `MemoryHigh=` | `memory.high` | Throttle limit. "Memory usage may go above the limit if unavoidable, but the processes are heavily slowed down and memory is taken away aggressively" (systemd.resource-control(5), MemoryHigh=). |
| `MemorySwapMax=` | `memory.swap.max` | "Absolute limit on swap usage of the executed processes in this unit" (systemd.resource-control(5), MemorySwapMax=). Not set in this run, so swap was limited only by the 33G swap file. |
| `MemoryLow=` | `memory.low` | Protection during reclaim: the unit "is treated as if it was using less memory", and memory "may still be reclaimed to avoid invoking the OOM killer" (systemd.resource-control(5), MemoryMin=/MemoryLow=). It is useless here: the unit is the one being reclaimed. |
| `OOMPolicy=continue` | (`memory.oom.group` stays 0) | "If set to continue and a process in the unit is killed by the OOM killer, this is logged but the unit continues running" (systemd.service(5), OOMPolicy=). |
| `KillMode=mixed` | | SIGTERM to the main process, SIGKILL to the rest of the cgroup on stop (systemd.kill(5), KillMode=). |

**Kernel statements (cgroup-v2.rst, "Memory Interface Files" unless noted).**

- `memory.max`: "Memory usage hard limit." "If a cgroup's memory usage reaches this limit and can't be reduced, the OOM killer is invoked in the cgroup." `memory.events` "max": "If direct reclaim fails to bring it down, the cgroup goes to OOM state."
- `memory.high`: "the processes of the cgroup are throttled and put under heavy reclaim pressure." "Going over the high limit never invokes the OOM killer".
- `memory.swap.max`: "If a cgroup's swap usage reaches this limit, anonymous memory of the cgroup will not be swapped out."
- `memory.current`: "The total amount of memory currently being used by the cgroup and its descendants." The Memory section tracks "Userland memory - page cache and anonymous memory." `memory.stat` `file` is "memory used to cache filesystem data".
- "Memory Ownership": "A memory area is charged to the cgroup which instantiated it and stays charged to the cgroup until the area is released." So the page cache of the npz writes counts toward `memory.max` of the unit.
- "Usage Guidelines": "“memory.high” is the main mechanism to control memory usage."

**What "memory peak" and "memory swap peak" are.** systemd logs them at unit stop in `unit_log_resources` (`src/core/unit.c` of systemd main, metrics `CGROUP_MEMORY_PEAK` "memory peak" and `CGROUP_MEMORY_SWAP_PEAK` "memory swap peak"). They map to `memory.peak` and `memory.swap.peak` (`src/core/cgroup.c`, `unit_get_memory_accounting`; this mapping was read from a summary, not verbatim). The kernel doc: `memory.peak` is "The max memory usage recorded for the cgroup and its descendants", and `memory.swap.peak` is "The max swap usage recorded". So "24G memory peak" is the highest `memory.current`, anonymous plus page cache, and it sat at the limit.

**Why the unit was not killed (inferred from the semantics).** At `memory.max` the kernel first reclaims: it drops clean page cache and swaps anonymous pages out. The OOM killer runs only when reclaim cannot bring usage under the limit. Swap had room (33G file, no `memory.swap.max`), so reclaim always succeeded. The process kept running from swap. A 24G peak with a 15.6G swap peak is that state. If swap had filled, the kernel would have OOM-killed a process in the unit. With `OOMPolicy=continue` the unit would have gone on, but see the risk below.

**Risk in the current code (verified).** If the OOM killer kills a pool worker, `map_ordered` retries once and then raises `WorkerCrashed` (`pool.py:61-68`). `evaluate_stage2` catches any `Exception` at its batch boundary and returns a failed evaluation (`evaluate.py:275-277`). `rate_finalists` then writes a "rated" line with that status, and a failed rating "is written and not retried" (`bike_search.py:238-240`). So an OOM in a worker silently loses that finalist. If the main process is killed, the unit ends, and a re-run resumes.

**Recommendation for a long CPU-bound job on a 30 GB box.**

- Keep `MemoryMax=` as the last line of defense, below physical RAM with room for the desktop and the page cache: 24G is fine.
- Add `MemoryHigh=` a few GB below it, for example 20G. The unit then slows down before the hard limit, and the page cache is reclaimed first.
- Add `MemorySwapMax=` small, for example 4G. A job whose working set does not fit should fail in minutes, not run for hours from swap.
- Use `OOMPolicy=stop`. An OOM then ends the unit cleanly, and `bike_search run` resumes on the next start. Today, `continue` lets a worker OOM become a failed finalist line.

### 4. Sequential or parallel

The full spec (`examples/bike_search.json`) has 3 ratios, 1 cooling and `finalists: 5`. That is at most 15 ratings, not 30. At about 3 h each, that is about 45 h.

| Option | Memory per rating | Cores | Change | Verdict |
|---|---|---|---|---|
| (a) Finalists one after another, current code | about 30 GB, grows with strokes | main 1 + pool 8 during stroke solves | none | Not safe. Each rating swaps. A rating with more strokes than this one fills the swap. |
| (b) Pool over finalists | about 30 GB each today | each rating already starts 8 workers per stroke | new pool in `rate_finalists` | Not possible today. After the fix (d), 2 ratings with `--workers 4` each would fit in memory. The gain is limited because the stroke pools would compete for the same 16 logical cores. |
| (c) Pool over rating speeds | the strokes are keyed by rpm, so speeds share no strokes | up to 6 x 8 | a larger change in `rate_context` and `check_requirement` | Speeds are independent except `self.warm` (warm starts cross speeds; numbers equal to 4.6e-13 per CLAUDE.md) and the per-ctx caches. `check_requirement` stops at the first failing speed, so it is sequential by design. The code does not parallelise speeds now. Not the smallest change. |
| (d) Drop the B arrays from the in-memory stroke cache | about 0.5 MB per stroke, plus about 3 to 5 GB base and pool | as (a) | a few lines in `ThermalContext.stroke` | Smallest change that makes (a) safe. No npz read-back is needed in density mode, because `point_heat` needs only `element_w`. |

**Why (d) needs no read-back.** The npz cache stays as it is (it serves the web `b_waveform` and the next run). The rating needs only the loss results it already computed. In wire mode, `point_heat` also needs `b_coil`. The fix can keep `b_coil` in wire mode only, or compute the skin and proximity parts once per stroke and keep those numbers.

## Recommendation

1. Code change (not made here): in `src/srmapp/thermal.py`, `ThermalContext.stroke`, next to the existing `a=None` line (`thermal.py:311`), also replace `fields.stator.b` and `fields.rotor.b` with empty arrays, and `fields.b_coil` too when `self.wire` is None. Add one test that a held stroke carries no B and that a rating gives equal numbers. Memory per stroke drops from about 101 MB to about 0.5 MB.
2. Run the finalists strictly one after another (the current `rate_finalists` loop). Keep `--workers` at the default 8 for the stroke pools.
3. Run the unit with `MemoryHigh=20G -p MemoryMax=24G -p MemorySwapMax=4G -p OOMPolicy=stop -p KillMode=mixed`. Until the fix is merged, do not start the full search. With these limits the current code would be OOM-killed in the first rating.

## What to measure first (about 20 minutes)

Goal: confirm about 101 MB of anonymous memory per held stroke, and about 0 after the fix.

1. Start a transient scope: `systemd-run --user --scope -p MemoryMax=24G -p MemorySwapMax=0 python probe.py` (script outside the repo, with `if __name__ == "__main__"`).
2. In the probe, build the `ThermalContext` of finalist `e09b86041e59` (winding 42 turns, 1 path, 147.3 A) from its cached map in `cache-bike` (no map solve).
3. Call `ctx.stroke(rpm, torque)` for about 20 torques at 2 speeds. Many hit the npz cache (no FE solve). A miss costs about 30 s.
4. Every 5 s, log `memory.current`, `memory.swap.current` and `anon`, `file` from the scope's `memory.stat`, and the main process RSS.
5. Expected: `anon` rises about 101 MB per new key. `file` rises by the npz size per miss and falls under pressure. Repeat with the B arrays stripped. `anon` should stay flat.

## Verified and inferred

- Verified from code: what `ThermalContext.strokes` holds, the array shapes, `rotor_pitches` = 6 for the 8/6, what `point_heat` reads, the pool per stroke, the worker count, the finalist failure path.
- Verified from files: the npz array shapes and sizes, 309 new npz files during the rating, the unit summary line, no OOM kill in the kernel log.
- Verified from man pages on this machine: the systemd settings. Verified from docs.kernel.org (kernel 7.4.0-rc5 page; this machine runs 7.0.0): the cgroup v2 statements. Verified from systemd main `unit.c`: the "memory peak" log line. Not verbatim: the metric-to-file table in `cgroup.c`.
- Inferred: the per-process memory of the pool workers, the node count of the mesh, the split of CPU between search and rating, the anon/file split at the peak (the unit is gone, so `memory.stat` cannot be read now), and the typical stroke count per speed.

## Open items

1. The anon/file split at the peak is not measured. The 20-minute probe answers it.
2. The worker memory per process is an estimate. Read it with `ps -o rss` during one stroke solve.
3. `rate_finalists` writes a failed rating and does not retry it. A `WorkerCrashed` from an OOM should probably count as a stop, not a failed finalist. This is an owner call.
4. A new pool per stroke spawns 8 processes about 300 times per rating. The start cost per stroke is not measured.
