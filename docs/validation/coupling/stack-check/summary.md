# Stack check of study H design 1af17833ae68, 2026-12-19

Owner decision 2026-12-19 ("Stack check, then full accuracy"). Study H design 1af17833ae68 (seed 1, 6/4, alternating poles): coupling cost 21 % at base and 14 % at top at its 58.2 mm stack (s0), but only 2.7 % and 3.0 % at 80.6 mm (s1). Question: why.

Runs on the LattePanda, main 2c41499 (srmapp 0.27.0, srmcore 0.8.0), screening mesh, study cache (`cache-bike-studies`), one at a time, each in `systemd-run --user --scope` (MemoryHigh 20G, MemoryMax 24G, MemorySwapMax 4G):
`python examples/coupling_check.py <setup> --cache-dir cache-bike-studies --max-passes 12 --json <name>.json`
through a thin wrapper that calls the script's `main()` unchanged and logs each joint run (strength, valid) and each uncoupled stroke (phases on, peak phase current, firing angles), `*-calls.jsonl`.

Setups: s0 and s1 exported from the study page; 64, 70 and 75 mm are s0 with only `stack_length` changed. The export carries no `j_limit` (the study used 20 A/mm²; the case evaluation screens at 40 A/mm²), but the windings chosen for s0 and s1 equal the study's, and the coupling changes equal the study lines' to four digits (s0 -21.03 / -14.29 %, s1 -2.72 / -3.00 %).

## Per stack

Ratios are of the need (27.70 N·m at base, 30 kW at top). coupling_check asks each stroke for 1.12 x the required EM torque, so its uncoupled shaft ratio is about 1.00 and its coupled ratio is about 1 + rel. The study's goal values scale the envelope (which has headroom above 1.12) by the EM coupling change; for s0 and s1 they are given in the last column.

| Stack mm | Winding (turns, paths, current limit A) | Point | Uncoupled | Coupled | rel (coupling change) | Passes | Settled | Last strength | Phases on | Peak phase current A | Study goal value |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 58.2 (s0) | 57, 2, 131.4 | base | 1.000 | 0.790 | -21.0 % | 5 | yes | 1 | 2.20 | 131.4 | 0.935 |
| | | top | 1.003 | 0.859 | -14.3 % | 4 | yes | 1 | 2.55 | 108.8 | 1.229 |
| 64.0 | 27, 1, 132.4 | base | 1.002 | 0.851 | -15.1 % | 5 | yes | 1 | 2.15 | 130.4 | |
| | | top | 1.007 | 0.899 | -10.7 % | 5 | yes | 1 | 2.60 | 111.7 | |
| 70.0 | 51, 2, 130.9 | base | 1.000 | 0.916 | -8.5 % | 4 | yes | 1 | 2.05 | 130.9 | |
| | | top | 1.003 | 0.924 | -7.9 % | 5 | yes | 1 | 2.70 | 114.5 | |
| 75.0 | 49, 2, 129.9 | base | 0.998 | 0.885 | -11.3 % | 4 | yes | 1 | 2.10 | 123.8 | |
| | | top | 1.003 | 0.935 | -6.8 % | 3 | yes | 1 | 2.45 | 117.7 | |
| 80.6 (s1) | 24, 1, 130.6 | base | 1.000 | 0.973 | -2.7 % | 7 | yes | 1 | 2.25 | 130.6 | 1.283 |
| | | top | 1.002 | 0.971 | -3.0 % | 3 | yes | 1 | 2.50 | 120.4 | 1.235 |
| 80.6 (s1), --max-passes 16 | 24, 1, 130.6 | base / top | same as above | 0.973 / 0.971 | -2.7 / -3.0 % | 7 / 3 | yes | 1 | 2.25 / 2.50 | 130.6 / 120.4 | |

Every pass of every run found a valid stroke at strength 0.875 or 1; all ten points settled at full strength (last change 0.04 to 0.25 %, flux residual 0.03 to 0.63 %). Peak phase current = the stroke's current limit (the stroke chops at it); the coupled strokes peak at the same value.

Where the loss arises (torque at base / top, against the uncoupled stroke):

| Stack mm | Peak ampere-turns per pole, base / top | Firing angles on / off, deg mech, base; top | All-phase FE at the uncoupled currents ("first") | Added by the coupled re-run | Total |
|---|---|---|---|---|---|
| 58.2 | 3745 / 3101 | 34.0 / 81.0; 32.0 / 78.0 | -6.4 / -5.5 % | -14.6 / -8.7 pts | -21.0 / -14.3 % |
| 64.0 | 3520 / 3017 | 35.0 / 80.0; 32.0 / 78.0 | -5.4 / -5.5 % | -9.7 / -5.2 pts | -15.1 / -10.7 % |
| 70.0 | 3338 / 2921 | 35.5 / 78.5; 32.0 / 78.0 | -4.8 / -5.5 % | -3.6 / -2.4 pts | -8.5 / -7.9 % |
| 75.0 | 3033 / 2884 | 35.5 / 78.5; 30.5 / 76.5 | -4.9 / -5.0 % | -6.4 / -1.8 pts | -11.3 / -6.8 % |
| 80.6 | 3133 / 2889 | 35.5 / 78.5; 30.5 / 76.5 | -4.7 / -4.7 % | +2.0 / +1.7 pts | -2.7 / -3.0 % |

Ampere-turns per pole = (turns / paths) x peak phase current. Mutual-flux asymmetry is 0.1 to 0.8 % at every point (alternating poles).

Run times: 566, 608, 587, 494 and 556 s (each with a new screening map at its stack, evaluate 267 to 275 s), and 77 s for the 16-pass rerun (all cached). 45 new all-phase FE strokes.

## What it shows

- The change is not one jump between s0 and s1. At top speed the coupling loss falls steadily with the stack: 14.3, 10.7, 7.9, 6.8, 3.0 %. At base it falls overall but not monotonically: 21.0, 15.1, 8.5, 11.3, 2.7 % (75 mm loses more than 70 mm).
- A winding change does not explain it. The scan picks a new winding at every stack, the equivalent turns falling steadily (28.5, 27, 25.5, 24.5, 24) at about 130 A, and the switches between 1 and 2 paths do not line up with the steps. Between 75 and 80.6 mm the peak ampere-turns per pole are about equal (2884 / 2889 at top, 3033 / 3133 at base) and the firing angles are the same, yet the loss falls from 6.8 to 3.0 % at top and from 11.3 to 2.7 % at base.
- The plain all-phase FE solve at the uncoupled currents costs an almost constant 4.7 to 6.4 % at every stack. The stack dependence comes from the coupled re-run, which moves the phase currents under the same bus voltage and firing angles: it takes 14.6 points more at 58.2 mm and gives 2.0 points back at 80.6 mm (base). Inferred, not tested: the re-run's result depends on how much voltage headroom the stroke has to drive the changed currents, and that changes with the stack and turns.
- s1 at 16 passes gives exactly the same result as at 12 (it settles in 7 and 3 passes), so its -2.7 / -3.0 % is not a pass-limit artefact.

## Files

- `s0-58mm.json`, `s0-64mm.json`, `s0-70mm.json`, `s0-75mm.json`, `s1-81mm.json`, `s1-81mm-16passes.json`: `coupling_check.py --json` output.
- `*-calls.jsonl`: the wrapper logs (per joint run and per uncoupled stroke).
- `1af17833ae68-s0.srm-setup.json`, `1af17833ae68-s1.srm-setup.json` (exported), `1af17833ae68-s0-64mm.srm-setup.json`, `-70mm`, `-75mm` (s0 with the stack changed).
- `study-lines.json`: study H's design lines s0 to s4 of this cross-section (winding, ratios, goal values, coupling).
