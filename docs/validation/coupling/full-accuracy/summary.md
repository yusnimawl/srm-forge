# Full-accuracy coupled check of study H designs, 2026-12-19

Owner decision 2026-12-19 ("Stack check, then full accuracy"). Runs on the LattePanda, main fa4e311 (srmapp 0.27.0, srmcore 0.8.0), study cache (`cache-bike-studies`), one at a time, each in `systemd-run --user --scope` (MemoryHigh 20G, MemoryMax 24G, MemorySwapMax 4G):
`python examples/coupling_check.py <design>-full.srm-setup.json --cache-dir cache-bike-studies --max-passes 12 --json <design>-full.json`
through a thin wrapper that calls the script's `main()` unchanged and logs each joint run, each uncoupled stroke (phases on, peak phase current) and the evaluation (winding, envelope values), `*-calls.jsonl`.

Designs: the three lightest feasible stacks of study H from three different cross-sections, plus the stack with the highest worst coupled ratio, which is not among them. Each setup was exported from the study page (`*-screening.srm-setup.json`) and copied with only `geometry.preset` set to "full" (`*-full.srm-setup.json`).

| Design | Why | Pole set | Mass kg | Stack mm |
|---|---|---|---|---|
| seed1-e460d8d749db-s0 | lightest | 12/8 | 8.08 | 61.8 |
| seed2-455f815f7702-s1 | 2nd lightest | 8/6 | 8.42 | 93.3 |
| seed3-a2a6697625b4-s0 | 3rd lightest | 6/4 | 8.51 | 71.8 |
| seed3-33c2faff1cb9-s4 | highest worst coupled ratio (1.684 at screening) | 8/6 | 17.19 | 151.9 |

## Results at full accuracy

Ratios are of the need (27.70 N·m at base, 30 kW at top). coupling_check asks each stroke for 1.12 x the required EM torque ("ask"; lowered in 1 % steps when no stroke reaches it), so its uncoupled shaft ratio is about the ask share and its coupled ratio about the ask share x (1 + rel). "Goal value" is the number study H gates on, rebuilt the same way: the envelope torque at base (power at top) x (1 + the EM coupling change). It reproduces study H's own value for 1af17833ae68-s0 at screening (0.935).

| Design | Point | Winding (turns, paths, A) | Ask | Uncoupled | Coupled | rel | Goal value | Passes | Settled | Last strength | Strengths | Phases on | Peak phase current A | Last change | Flux residual | Coupled s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| e460 | base | 159, 4, 151.3 | **93 %** | 0.932 | 0.988 | +6.0 % | (1.108) | 2 | yes | 1 | 1, 1 | 3.00 | 146.6 | 0.11 % | 0.32 % | 203 |
| e460 | top | 159, 4, 151.3 | **97 %** | 0.973 | 1.055 | +8.4 % | (1.172) | 2 | yes | 1 | 1, 1 | 3.00 | 151.3 | 0.30 % | 0.72 % | 197 |
| 455f | base | 30, 1, 131.4 | 100 % | 1.002 | 0.796 | -20.6 % | 1.105 | 6 | yes | 1 | 0.5, 0.75, 0.875, 1, 1, 1 | 2.47 | 108.8 | 0.08 % | 0.18 % | 363 |
| 455f | top | 30, 1, 131.4 | 100 % | 1.007 | 0.814 | -19.3 % | 1.373 | 5 | yes | 1 | 0.5, 1, 1, 1, 1 | 2.67 | 88.3 | 0.11 % | 0.46 % | 372 |
| a2a6 | base | 65, 2, 137.2 | 100 % | 1.002 | 0.910 | -9.2 % | 1.057 | 4 | yes | 1 | 1, 1, 1, 1 | 1.95 | 137.2 | 0.01 % | 0.04 % | 225 |
| a2a6 | top | 65, 2, 137.2 | 100 % | 1.007 | 0.962 | -4.5 % | 1.394 | 3 | yes | 1 | 1, 1, 1 | 2.20 | 107.2 | 0.01 % | 0.05 % | 174 |
| 33c2 | base | 22, 1, 144.7 | 100 % | 1.010 | 0.989 | -2.0 % | **1.731** | 3 | yes | 1 | 1, 1, 1 | 2.40 | 98.5 | 0.05 % | 0.40 % | 184 |
| 33c2 | top | 22, 1, 144.7 | 100 % | 1.003 | 0.994 | -0.9 % | **1.895** | 3 | yes | 1 | 1, 1, 1 | 2.53 | 90.4 | 0.00 % | 0.02 % | 170 |

The e460 goal values in brackets are computed at the lowered ask, so they are not gate values: no stroke reaches 1.12 x the required EM torque with this winding, which study H counts as "no stroke at base" (and at top). All eight coupled strokes settled at full strength. Run times (full map plus winding scan, then both coupled points): e460 2048 s, 455f 2247 s, a2a6 1781 s, 33c2 1902 s; the full map and scan took 1375 to 1637 s of each. In all 2 h 13 min, 28 new FE strokes, 4 new full maps.

## Against study H (screening)

Screening / full. Envelope = the uncoupled envelope torque ratio at base.

| Design | Winding, screening / full | Envelope | Goal value at base | rel at base | Goal value at top | rel at top | Passes 1.12 at both points at full |
|---|---|---|---|---|---|---|---|
| e460 | 31, 1, 141.1 / 159, 4, 151.3 | 1.062 / 1.051 | 1.083 / no stroke at the full ask | +2.2 / +6.0 % | 1.121 / no stroke at the full ask | +1.2 / +8.4 % | no |
| e460, full with the study's j_limit | 31, 1, 141.1 / 125, 4, 141.4 | 1.062 / 1.051 | 1.083 / 1.072 | +2.2 / +2.2 % | 1.121 / 1.108 | +1.2 / +1.2 % | no |
| 455f | 30, 1, 132.1 / 30, 1, 131.4 | 1.360 / 1.354 | 1.168 / 1.105 | -15.8 / -20.6 % | 1.377 / 1.373 | -19.4 / -19.3 % | no (base) |
| a2a6 | 65, 2, 137.4 / 65, 2, 137.2 | 1.151 / 1.151 | 1.058 / 1.057 | -9.1 / -9.2 % | 1.402 / 1.394 | -4.0 / -4.5 % | no (base) |
| 33c2 | 22, 1, 129.9 / 22, 1, 144.7 | 1.592 / 1.763 | 1.684 / 1.731 | +6.5 / -2.0 % | 1.695 / 1.895 | -0.9 / -0.9 % | **yes** |

Two runs explain the winding differences:
- e460: the export carries no `j_limit`, so the case evaluation screens the RMS current at 40 A/mm² instead of the study's 20 A/mm². The screening export alone already picks 40 turns, 1 path, 151.5 A (not the study's 31, 1, 141.1). The full setup with only `winding.j_limit` set to 2.0e7 picks 125 turns, 4 paths, 141.4 A (31.25 equivalent turns, as the study) and reaches the full ask at both points: goal values 1.072 and 1.108, coupling +2.2 and +1.2 % as at screening (459 s, the full map cached). Files `seed1-e460d8d749db-s0-full-jlimit.*`.
- 33c2: the screening export reproduces the study exactly (22, 1, 129.9 A, envelope 1.592). At full mesh the ripple-limited current rises to 144.7 A and the envelope to 1.763 (+10.8 %): the ripple limit reads the lowest incremental inductance from the map, which the full map gives differently.

For 455f and a2a6 the export gives the study's winding at full mesh (the current limits differ by under 1 A).

## What it shows

- Only seed3-33c2faff1cb9-s4 (8/6, 17.2 kg, 151.9 mm) passes 1.12 at both points at full accuracy: 1.731 at base and 1.895 at top, coupling -2.0 and -0.9 %, settled in 3 passes. It rises from screening (1.684 / 1.695) because its current limit and envelope rise at the full mesh.
- None of the three lightest designs passes 1.12 at base at full accuracy: 455f 1.105 (its coupling loss at base grows from 15.8 % at screening to 20.6 % at full), a2a6 1.057 (already 1.058 at screening), e460 1.072 with the study's winding rule (1.083 at screening), and with the export's default screen no stroke reaches the full ask. All three were feasible in study H only because its margin is 1.05; at full accuracy 455f, a2a6 and e460 (study j_limit) still clear 1.05 at both points.
- At top speed 455f (1.373), a2a6 (1.394) and 33c2 (1.895) clear 1.12 at full accuracy; e460 does not (1.108 with the study's j_limit; no stroke at the full ask with the export's default screen).
- The mutual-flux asymmetry is large on 455f (90.9 % at base, 47.2 % at top) and moderate on 33c2 (26.6 / 15.5 %), against 0.0 to 0.1 % on the 12/8 and 6/4 designs: with alternating poles the 8/6 phases are not all alike (8/6 N S N S S N S N has two same-sign neighbour pairs).

## Files

- `<design>-full.json`, `<design>-full-calls.jsonl`: coupling_check output and the wrapper log for the four designs; `seed1-e460d8d749db-s0-full-jlimit.*`: the e460 rerun with the study's j_limit.
- `<design>-screening.srm-setup.json` (exported from the study page), `<design>-full.srm-setup.json` (preset "full"), `seed1-e460d8d749db-s0-full-jlimit.srm-setup.json`.
- `study-lines.json`: study H's screening lines of the four designs.
