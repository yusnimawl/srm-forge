# Overlap check on the continuation branch, 2026-12-18

Runner test of branch `claude/coupling-continuation-179753081110904` at d9541da (srmapp 0.26.0, srmcore 0.8.0; coupling strengths 1, then `CONTINUATION` 0.5 and 0.25; `MAX_PERIODS` 200). Not a merge. Run from a separate worktree with `PYTHONPATH=src`; main and srm-web stayed on fb64ff3.

Command, one design at a time, each in `systemd-run --user --scope` (MemoryHigh 20G, MemoryMax 24G, MemorySwapMax 4G):
`python examples/coupling_check.py docs/validation/coupling/overlap-diag/<design>.srm-setup.json --cache-dir cache-bike-studies --max-passes 8 --json <design>.json`
The script ran through a thin wrapper that calls its `main()` unchanged and logs every `joint_stroke` call (strength, valid, converged, beyond, periods), to count the passes below full strength; the JSON gives only the last pass's strength. The stroke cache grew from 168 to 193 files: 25 new all-phase FE strokes (pass 1 at each point came from the cache).

Designs: study F's `15aa172262e9-s0` (53 turns, 2 paths, 117.0 A) and `2d891b7895c9-s2` (22 turns, 1 path, 117.6 A); 355 V, ratio 12, continuous conduction allowed, ask share 100 % at both points.

## Results

Torques are shaft torques in N·m. Ratio = torque / need (at top speed, power at top / required peak power). "Main" = the overlap check on main (srmapp 0.25.0, 2026-12-17, 1 pass, unsettled).

| Design | Point | Passes | Last strength | Last change | Flux residual | Unsettled | Need | Uncoupled (ratio) | Coupled (ratio) | rel | Coupled on main | Run time s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 15aa | base | 8 | 0.5 | 1.9e-11 | 2.1e-10 | **yes** | 27.70 | 27.91 (1.007) | 19.06 (0.688) | -31.7 % | 22.15 | 370 |
| 15aa | top | 8 | 0.5 | 1.0e-12 | 1.6e-11 | **yes** | 18.00 | 18.01 (1.001) | 13.82 (0.767) | -23.3 % | 14.39 | 295 |
| 2d89 | base | 5 | 1 | 0.17 % | 0.68 % | no | 27.70 | 27.68 (0.999) | 13.44 (0.485) | -51.5 % | 20.79 | 182 |
| 2d89 | top | 8 | 0.5 | 3.7e-14 | 8.0e-14 | **yes** | 18.00 | 18.04 (1.002) | 12.19 (0.677) | -32.5 % | 14.02 | 224 |

Evaluate (map from cache, winding scan): 54 s (15aa) and 95 s (2d89). Whole runs: 725 s and 506 s.

## Passes below full strength

| Design | Point | Pass strengths, in order | Below full strength | No valid strength |
|---|---|---|---|---|
| 15aa | base | 0.5 x 8 | 8 of 8 | 0 |
| 15aa | top | 0.5 x 8 | 8 of 8 | 0 |
| 2d89 | base | 0.5, 1, 1, 1, 1 | 1 of 5 | 0 |
| 2d89 | top | 0.5 x 8 | 8 of 8 | 0 |

25 of 29 passes ran below full strength. Strength 0.25 was never needed: 0.5 gave a valid stroke at every pass where 1 did not.

Why the full model failed at each of those 25 passes: on 12 the periodic state did not converge in 200 periods (15aa base 6, 15aa top 4, 2d89 base 1, 2d89 top 1); on 13 it converged but a phase went beyond the current limit without a single pulse (15aa base 2, 15aa top 4, 2d89 top 7).

## What it shows

- Only 2d89 at base settles: full strength from pass 2, settled at pass 5 (change 0.17 %, residual 0.68 %). Its coupled torque is 13.44 N·m, 0.485 of the need, 51.5 % below the uncoupled stroke at the same firing angles. Coupled RMS current is 68.6 A against 56.1 A uncoupled.
- At the other three points, the continuation stalls at strength 0.5. From pass 5, the half-strength run converges in 2 periods and returns the same currents (change 1e-11 or less), so the next pass solves FE at the same currents, and the full model fails there again. The flux residual falls to 1e-10 or less, but a pass at reduced strength never settles, so these points end unsettled at the pass limit. Inferred, not tested: the strength never steps up between passes, so the linearisation point does not move past the half-strength solution.
- Power at top with coupling counted: 0.767 (15aa) and 0.677 (2d89) of the required power, both unsettled, against 1.12 needed. Torque at base: 0.688 (15aa, unsettled) and 0.485 (2d89, settled).
- All four coupled torques are lower than on main (one pass, unsettled): by 14 % (15aa base), 4 % (15aa top), 35 % (2d89 base) and 13 % (2d89 top).

## Files

- `15aa172262e9-s0.json`, `2d891b7895c9-s2.json`: `coupling_check.py --json` output (per point: passes, strength, last change, flux residual, unsettled, torques, ripple, phase RMS currents, firing angles).
