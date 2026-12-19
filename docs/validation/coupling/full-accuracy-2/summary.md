# Full-accuracy coupled check of study H designs, second batch, 2026-12-19

Owner decision 2026-12-19 ("Lighter passes, then heat"). Runs on the LattePanda, main fa4e311 (srmapp 0.27.0, srmcore 0.8.0), study cache (`cache-bike-studies`), one at a time, each in `systemd-run --user --scope` (MemoryHigh 20G, MemoryMax 24G, MemorySwapMax 4G), 09:09 to 11:18 WIB (`run.sh`, `times.txt`):
`python examples/coupling_check.py <design>-full.srm-setup.json --cache-dir cache-bike-studies --max-passes 12 --json <design>-full.json`
through the same thin wrapper as the first batch (`*-calls.jsonl`: each joint run, each uncoupled stroke and the evaluation). All four exited 0.

Designs: the four lightest stacks of study H that clear 1.12 at both points on screening (`study-lines.json` holds study H's screening lines of the four). Each setup was exported from the study page (`*-screening.srm-setup.json`) and copied with `geometry.preset` set to "full" and `winding.j_limit` set by hand to 2.0e7 A/m² (the study's cap; the export drops it, see PR #74), `*-full.srm-setup.json`.

| Design | Pole set | Mass kg | Stack mm |
|---|---|---|---|
| 33c2-s0 | 8/6 | 9.04 | 78.1 |
| 455f-s2 | 8/6 | 10.04 | 112.1 |
| a2a6-s1 | 6/4 | 10.59 | 90.1 |
| f954-s1 | 6/4 | 10.63 | 130.5 |

## Results at full accuracy

Ratios are of the need (27.70 N·m at base, 30 kW at top). "Goal value" is the number study H gates on, rebuilt the same way as in `../full-accuracy/summary.md`: the envelope torque at base (power at top) x (1 + the EM coupling change). Every stroke reached its full ask.

| Design | Point | Winding (turns, paths, A) | Ask | Uncoupled | Coupled | rel | Goal value | Passes | Settled | Last strength | Strengths | Phases on | Peak phase current A | Last change | Flux residual | Coupled s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 33c2-s0 | base | 59, 2, 133.3 | 100 % | 1.002 | 0.986 | -1.5 % | 1.163 | 7 | yes | 1 | 1, 1, 1, 1, 1, 1, 1 | 2.60 | 133.3 | 0.01 % | 0.07 % | 375 |
| 33c2-s0 | top | 59, 2, 133.3 | 100 % | 1.002 | 0.937 | -6.5 % | 1.440 | 4 | yes | 1 | 1, 1, 1, 1 | 2.67 | 91.6 | 0.00 % | 0.01 % | 229 |
| 455f-s2 | base | 28, 1, 136.2 | 100 % | 1.004 | 0.773 | -23.0 % | 1.219 | 5 | yes | 1 | 0.5, 1, 1, 1, 1 | 2.47 | 97.9 | 0.04 % | 0.15 % | 298 |
| 455f-s2 | top | 28, 1, 136.2 | 100 % | 1.021 | 0.917 | -10.2 % | 1.608 | 3 | yes | 1 | 0.75, 1, 1 | 2.40 | 89.4 | 0.31 % | 0.94 % | 201 |
| a2a6-s1 | base | 29, 1, 137.0 | 100 % | 1.000 | 1.041 | +4.1 % | 1.334 | 4 | yes | 1 | 1, 1, 1, 1 | 1.80 | 137.0 | 0.01 % | 0.01 % | 227 |
| a2a6-s1 | top | 29, 1, 137.0 | 100 % | 1.002 | 0.982 | -2.1 % | 1.440 | 3 | yes | 1 | 1, 1, 1 | 1.90 | 109.2 | 0.03 % | 0.19 % | 169 |
| f954-s1 | base | 22, 1, 133.8 | 100 % | 1.005 | 0.983 | -2.2 % | 1.256 | 5 | yes | 1 | 0.875, 1, 1, 1, 1 | 2.00 | 133.8 | 0.10 % | 0.10 % | 271 |
| f954-s1 | top | 22, 1, 133.8 | 100 % | 1.005 | 0.964 | -4.1 % | 1.376 | 4 | yes | 1 | 1, 1, 1, 1 | 1.85 | 110.8 | 0.01 % | 0.04 % | 198 |

## Against study H (screening)

Screening / full.

| Design | Pole set | Mass kg | Stack mm | Winding, screening / full | Envelope torque, screening / full | Goal value at base, screening / full | rel at base | Goal value at top, screening / full | rel at top | Passes 1.12 at both points at full | Run s |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 33c2-s0 | 8/6 | 9.04 | 78.1 | 59, 2, 129.4 / 59, 2, 133.3 | 1.155 / 1.180 | 1.128 / 1.163 | -2.7 / -1.5 % | 1.423 / 1.440 | -5.9 / -6.5 % | yes | 2141 |
| 455f-s2 | 8/6 | 10.04 | 112.1 | 28, 1, 132.9 / 28, 1, 136.2 | 1.505 / 1.534 | 1.211 / 1.219 | -21.9 / -23.0 % | 1.510 / 1.608 | -14.5 / -10.2 % | yes | 2060 |
| a2a6-s1 | 6/4 | 10.59 | 90.1 | 29, 1, 136.2 / 29, 1, 137.0 | 1.276 / 1.287 | 1.314 / 1.334 | +3.3 / +4.1 % | 1.429 / 1.440 | -1.9 / -2.1 % | yes | 1834 |
| f954-s1 | 6/4 | 10.63 | 130.5 | 22, 1, 131.1 / 22, 1, 133.8 | 1.257 / 1.281 | 1.154 / 1.256 | -9.2 / -2.2 % | 1.344 / 1.376 | -3.8 / -4.1 % | yes | 1732 |
strokes before 290 maps 239 2026-12-19 09:09:31
33c2-s0 exit=0 seconds=2141 strokes 301 maps 240 2026-12-19 09:45:12
455f-s2 exit=0 seconds=2060 strokes 309 maps 241 2026-12-19 10:19:32
a2a6-s1 exit=0 seconds=1834 strokes 316 maps 242 2026-12-19 10:50:06
f954-s1 exit=0 seconds=1732 strokes 325 maps 243 2026-12-19 11:18:58
end

The full winding differs from the screening one only in the current limit: the ripple-limited current reads the lowest incremental inductance from the map, and the full map gives 0.8 to 3.9 A more (0.6 to 3.0 %). Turns and paths are the study's in all four.

## What it shows

- All four designs pass 1.12 at both points at full accuracy, and all four settle at full strength. Goal values at base are 1.163 (33c2-s0), 1.219 (455f-s2), 1.334 (a2a6-s1) and 1.256 (f954-s1); at top 1.440, 1.608, 1.440 and 1.376.
- 33c2-s0 (8/6, 9.04 kg, 78.1 mm) is the lightest design checked at full accuracy that passes at both points. The three lighter stacks of the first batch (8.1 to 8.5 kg, `../full-accuracy/summary.md`) fell below 1.12 at base. Its base margin is the smallest of the four (1.163); its coupling loss is small (-1.5 % at base, -6.5 % at top) and it needed 7 passes at base.
- 455f-s2 loses 23.0 % of its base torque to coupling (21.4 of 27.7 N·m coupled against 27.8 uncoupled; its first pass settles at strength 0.5) and 10.2 % at top, and still passes because its uncoupled envelope is large (1.534). Mutual asymmetry is 70 % at base, 48 % at top; coupled ripple is 0.97 and 1.14 (uncoupled 0.33 and 0.78).
- a2a6-s1 gains 4.1 % at base from coupling (its three phases carry equal currents; asymmetry under 0.1 %); f954-s1 loses 2.2 and 4.1 %.
- Largest last change 0.31 % (limit 0.5 %) and largest flux residual 0.94 % (limit 1 %), both on 455f-s2 at top.
- Run times (full map plus winding scan, then both coupled points): 33c2-s0 2141 s, 455f-s2 2060 s, a2a6-s1 1834 s, f954-s1 1732 s; 2 h 09 min in all, 35 new FE strokes, 4 new full maps.

## Files

- `<design>-full.json`, `<design>-full-calls.jsonl`, `<design>-full.log`: coupling_check output, the wrapper log and the console table for the four designs.
- `<design>-screening.srm-setup.json` (exported from the study page), `<design>-full.srm-setup.json` (preset "full", `winding.j_limit` 2.0e7).
- `study-lines.json`: study H's screening lines of the four designs.
- `run.sh`, `times.txt`: the chain and its timings.
