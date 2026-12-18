# Overlap check with the strength climb, 2026-12-18

Runner test of branch `claude/coupling-continuation-179753081110904` at a0e2d1f (srmapp 0.26.0, srmcore 0.8.0): after a pass at reduced strength L, the next pass tries full strength, then L + 0.5(1 - L) and L + 0.25(1 - L) (`STEP_UP`), then L, then the `CONTINUATION` strengths below L. Not a merge. Run from a separate worktree with `PYTHONPATH=src`; main and srm-web stayed on fb64ff3.

Command, one design at a time, each in `systemd-run --user --scope` (MemoryHigh 20G, MemoryMax 24G, MemorySwapMax 4G):
`python examples/coupling_check.py docs/validation/coupling/overlap-diag/<design>.srm-setup.json --cache-dir cache-bike-studies --max-passes 12 --json <design>.json`
As on the continuation run (`../overlap-continuation/`), a thin wrapper calls the script's `main()` unchanged and logs every `joint_stroke` call, which gives each pass's strength. The stroke cache grew from 193 to 213 files: 20 new all-phase FE strokes. By that count, passes 1 and 2 at every point and all of 2d89 base came from the cache (their currents equal the continuation run's).

Designs: study F's `15aa172262e9-s0` (53 turns, 2 paths, 117.0 A) and `2d891b7895c9-s2` (22 turns, 1 path, 117.6 A); 355 V, ratio 12, continuous conduction allowed, ask share 100 % at both points.

## Results

Torques are shaft torques in N·m. Ratio = torque / need (at top speed, power at top / required peak power). "d9541da" = the continuation run without the climb (8 passes at most).

| Design | Point | Passes | Last strength | Last change | Flux residual | Unsettled | Need | Uncoupled (ratio) | Coupled (ratio) | rel | d9541da coupled | Run time s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 15aa | base | 6 | 1 | 0.41 % | 0.26 % | no | 27.70 | 27.91 (1.007) | 14.83 (0.535) | -46.9 % | 19.06, unsettled | 120 |
| 15aa | top | 12 | 0.5 | 10.74 % | 18.55 % | **yes** | 18.00 | 18.01 (1.001) | 12.58 (0.699) | -30.2 % | 13.82, unsettled | 854 |
| 2d89 | base | 5 | 1 | 0.17 % | 0.68 % | no | 27.70 | 27.68 (0.999) | 13.44 (0.485) | -51.5 % | 13.44, settled | 70 |
| 2d89 | top | 8 | 1 | 0.23 % | 0.33 % | no | 18.00 | 18.04 (1.002) | 9.07 (0.504) | -49.7 % | 12.19, unsettled | 247 |

Evaluate (map from cache, winding scan): 54 s (15aa) and 94 s (2d89). Whole runs: 1034 s and 418 s.

## Strength per pass

| Design | Point | Strengths, in order | Below full strength | Failed full-strength runs |
|---|---|---|---|---|
| 15aa | base | 0.5, 0.75, 0.875, 1, 1, 1 | 3 of 6 | 3 (all converged, beyond without a single pulse) |
| 15aa | top | 0.5, 0.75, 0.5, 0.75, 1, 0.5, 0.625, 0.8125, 0.5, 0.625, 0.8125, 0.5 | 11 of 12 | 11 (5 not converged, 6 beyond) |
| 2d89 | base | 0.5, 1, 1, 1, 1 | 1 of 5 | 1 (not converged) |
| 2d89 | top | 0.5, 0.75, 0.8125, 0.8594, 0.9297, 0.9648, 1, 1 | 6 of 8 | 6 (4 not converged, 2 beyond) |

21 of 31 passes ran below full strength. 0.25 was never needed.

## What it shows

- Three of four points now settle at full strength: 15aa base (6 passes), 2d89 base (5) and 2d89 top (8). The 2d89 run reproduces the builder's local run exactly: base 13.44 N·m in 5 passes, top 9.07 N·m in 8 passes with strengths 0.5, 0.75, 0.8125, 0.859, 0.930, 0.965, 1, 1.
- 15aa at top does not settle. The full model gives a valid stroke at pass 5, but the next pass's full model fails, and after a full-strength pass the strengths tried are 1, then 0.5. The climb then repeats 0.5, 0.625, 0.8125 (passes 6 to 8 and 9 to 11): at each 0.8125 pass, the next pass finds no valid stroke at 1, 0.906, 0.859 or 0.8125, so it falls to 0.5 again. It ends at the pass limit with change 10.7 % and flux residual 18.6 %; its currents are still moving, so 12.58 N·m is not a coupled result. More than half of its 854 s went into the 13 joint runs that ran 200 periods without converging (475 s in all, 7 to 86 s each).
- With coupling settled, the overlap strokes lose about half their torque: 47 to 52 % below the uncoupled stroke at the same firing angles. Torque at base is 0.535 (15aa) and 0.485 (2d89) of the need; power at top for 2d89 is 0.504 of the required power, against 1.12 needed. The check keeps the uncoupled stroke's firing angles; it does not search new angles under coupling.

## Files

- `15aa172262e9-s0.json`, `2d891b7895c9-s2.json`: `coupling_check.py --json` output (per point: passes, strength of the last pass, last change, flux residual, unsettled, torques, ripple, phase RMS currents, firing angles).
