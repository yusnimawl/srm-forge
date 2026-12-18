# Study H: alternating poles, phases may overlap, 2026-12-18 to 2026-12-19

Owner decision 2026-12-18 ("Merge and run study"). Web app study `bb843c59-0313-4781-bef2-fa72d4ab2185`, "H alternating poles, overlap", on the LattePanda. main 9d758ec: srmapp 0.27.0, srmweb 0.16.0, srmcore 0.8.0. Started 2026-12-18 14:15:21, ended 2026-12-19 05:04:55 WIB (14 h 50 min). Memory: srm-web peaked at 3.1 GB, well within the service limits (MemoryHigh 20G, MemoryMax 24G).

## Spec

A copy of study F's stored spec (355 V bus, 420 V max, 170 A device peak, ratio 12, base share 0.65, aluminium coils, 10JNEX900, magnetic only, j_limit 2.0e7 A/m², 60 candidates, screening, stack solve, 180 mm length limit, boost on, jacket). Read back from the web app, it differs from each of F's three seed studies only in:

- `name`: "H alternating poles, overlap"
- `settings.coil_polarity`: "alternating" (every candidate 8/6 N S N S S N S N, 12/8 N S N S ..., 6/4 N S N S N S)
- `goals.single_pulse`: false (phases may overlap; the coupled check is the gate)
- `goals.max_passes`: 12
- `seeds`: [1, 2, 3] in one study (F ran each seed as its own study, with the same spec otherwise)

## Per seed

Ratios are of the need: torque at base / 27.70 N·m, power at top / 30 kW. "Coupled" numbers are the study's goal values: the envelope value times 1 + the coupled EM torque change of the stack's own settled coupled strokes. The study's feasibility margin is 1.05 (the resolved margin); the table also counts the feasible stacks at 1.12 at both points.

| | Seed 1 | Seed 2 | Seed 3 |
|---|---|---|---|
| Stacks evaluated (cross-sections) | 40 (12) | 36 (12) | 52 (12) |
| Feasible stacks | 15 (5 cross-sections) | 13 (4) | 25 (6) |
| Feasible at 1.12 at both points | 10 | 10 | 23 |
| Best coupled torque at base (settled) | 1.394 (a66889070c94-s4, 6/4, 24.0 kg) | 1.423 (455f815f7702-s4, 8/6, 13.3 kg) | 1.684 (33c2faff1cb9-s4, 8/6, 17.2 kg) |
| Best coupled power at top (settled) | 1.461 (8d3a2bb08b04-s3, 8/6, 16.7 kg) | 1.713 (455f815f7702-s4) | 1.695 (33c2faff1cb9-s4) |
| Best stack by the lower of the two (settled) | 8d3a2bb08b04-s2, 8/6, 14.7 kg, 113.0 mm: 1.311 / 1.460 | 455f815f7702-s4, 149.5 mm: 1.423 / 1.713 | 33c2faff1cb9-s4, 151.9 mm: 1.684 / 1.695 |
| Lightest feasible stack | e460d8d749db-s0, 12/8, 8.08 kg: 1.083 / 1.121 | 455f815f7702-s1, 8/6, 8.42 kg: 1.168 / 1.377 | a2a6697625b4-s0, 6/4, 8.51 kg: 1.058 / 1.402 |
| Stacks with own coupled strokes | 19 (15 settled at both points, 4 not) | 20 (16, 4) | 39 (36, 3) |
| Coupled strokes settled / not settled | at least 31 / 4 to 7 | at least 32 / 4 to 8 | at least 73 / 3 to 5 |
| Stacks carrying another stack's coupling | 4 | 2 | 12 |
| Run time | 4 h 15 min | 4 h 46 min | 5 h 48 min |

Binding reason, stacks per reason:

| Reason | Seed 1 | Seed 2 | Seed 3 |
|---|---|---|---|
| no stroke at base (the uncoupled stroke cannot reach 1.12 x the required EM torque) | 14 | 14 | 1 |
| no stroke at top | 3 | 0 | 0 |
| coupled torque (below 1.05 x the need after coupling) | 4 | 5 | 23 |
| coupling unsettled at base | 3 | 4 | 2 |
| coupling unsettled at top | 1 | 0 | 1 |
| feasible; the limit closest to failing: OD / length / torque / power | 7 / 4 / 2 / 2 | 2 / 6 / 5 / 0 | 12 / 8 / 5 / 0 |

How the stroke counts are read: each stack with its own coupled strokes has two (base and top). A design line records whether either point is unsettled and names the first unsettled point in the order base, then top. So "unsettled at top" means base settled; "unsettled at base" leaves top unknown, which gives the ranges above. Over the study: 78 stacks with own coupled strokes (156 strokes), at least 136 settled, 11 to 20 not settled.

## Against study F's designs

With alternating poles, study F's two overlap designs settled at 0.66 to 0.78 of the need (`../polarity/summary.md`). Study H's search ranks with alternating poles and the coupled check as the gate, and finds 43 stacks that reach 1.12 at both points with coupling counted, in 13 cross-sections over the three seeds. The best reach 1.31 to 1.68 at the lower of the two points. With single pulses (study F, grouped poles, no coupled gate) no design reached 1.12 at top speed.

## Open points

- 1af17833ae68 (seed 1, 6/4): coupling costs 21 % at base and 14 % at top at its 58.2 mm stack (s0), but only 2.7 % and 3.0 % at 80.6 mm (s1). The stack check that follows (`../stack-check/`) looks at why.
- All values are screening mesh. The full-accuracy runs that follow (`../full-accuracy/`) repeat the lightest feasible designs and the best one at the full mesh.
- The coupled numbers keep each stroke's uncoupled firing angles for every phase (`coupled_on_map`); no stroke was searched with coupling counted.
