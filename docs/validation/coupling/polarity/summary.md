# Coil polarity against phase coupling, 2026-12-18

Test of the coil polarity setting (`RadialSRMParams.coil_polarity`, branch `claude/project-thread-8rrpvp`) on study F's two overlap designs. srmapp 0.26.0 with the part-way step-down (c87738d), srmcore 0.8.0. Run on the Duet cloud machine (4 cores, 3 workers), screening maps built there, not on the LattePanda.

Command, per design and polarity:
`python examples/coupling_check.py <setup> --cache-dir <cache> --max-passes 12 --workers 3 --json <out>.json`
through a thin wrapper that logs each `joint_stroke` call (strength, valid, converged, beyond the limit, periods).
The grouped setups are `../overlap-diag/*.srm-setup.json`; the alternating setups here differ only in `"coil_polarity": "alternating"` in the machine.

- grouped (the default, every design so far): 8/6 poles N N N N S S S S
- alternating: 8/6 poles N S N S S N S N

The single-phase maps are the same physics under both polarities (only phase A is excited), so the uncoupled stroke, its firing angles and the winding are unchanged; only the all-phase solves differ.

## Results

Torques are shaft torques in N·m. Ratio = coupled torque / need (at top speed, power at top over the required peak power). "First" is the all-phase FE torque at the uncoupled stroke's own currents (pass 1, before any coupled re-run): the plain cross-saturation effect.

| Design | Point | Need | Uncoupled | First, grouped | First, alternating | Coupled, grouped (ratio) | Coupled, alternating (ratio) | Change |
|---|---|---|---|---|---|---|---|---|
| 15aa | base | 27.70 | 27.91 | 22.15 | 24.95 | 14.83 (0.535) | 18.72 (0.676) | +26 % |
| 15aa | top | 18.00 | 18.01 | 14.39 | 16.12 | 11.60 (0.644) | 14.10 (0.783) | +22 % |
| 2d89 | base | 27.70 | 27.68 | 20.79 | 24.24 | 13.44 (0.485) | unsettled (19.15 after 12 passes, 18.02 after 24) | not a result |
| 2d89 | top | 18.00 | 18.04 | 14.02 | 15.83 | 9.07 (0.504) | 11.88 (0.660) | +31 % |

Coupled minus uncoupled torque, over uncoupled: grouped -47, -36, -51, -50 %; alternating -33, -22, (-31), -34 %.
Passes to settle (alternating): 15aa base 6, top 6; 2d89 top 7. The 2d89 base point did not settle in 12 passes, nor in 24 (`--max-passes 24`, last change 26 %, flux residual 44 %): its currents swing from pass to pass. The 15aa grouped rows come from the part-way step-down run (base 6 passes, top 9 passes; the LattePanda's run without it, `../overlap-climb/`, did not settle at top).

## What it shows

- Alternating polarity cuts the coupling loss by about a third: the settled coupled output rises 22 to 31 %, and the first-pass FE torque at the same currents rises 12 to 17 %. The settled gain is larger than the model's 15 to 19 % error against measured motors; the first-pass gain is within it.
- It does not rescue these two designs: the best point reaches 0.78 of the need, against the 1.12 the gate asks for. The search picks designs on single-phase maps, where polarity plays no part, so a search that ranks by the coupled output with alternating polarity could find better ones (thicker back iron in particular: these yokes are 6.6 and 9.3 mm).
- The phase RMS currents are unequal under coupling (asymmetry 58 to 98 %); the check keeps phase A's firing angles for every phase.

## Files

- `*-alternating.json`, `*-grouped.json`: `coupling_check.py --json` output (`2d891b7895c9-s2-alternating-24passes.json`: the 24-pass rerun).
- `*-alt.srm-setup.json`: the alternating setups.

## Figures (2026-12-19)

- `img/coupled_output_polarity.png`: the settled coupled outputs of the table above (torque at base, power at top, over the need), grouped against alternating.
- `img/flux_grouped_vs_alternating.png`: one 2D FE snapshot of design 15aa, screening mesh, rotor 10° before phase A aligned, phases A and B both at 58.5 A per coil (117 A phase current, 2 paths), C and D off. At this fixed, equal current grouped gives more torque than alternating (43.1 against 29.1 N·m; at -5° 32.4 against 16.4, against 41.5 for the two phases alone added). So the alternating gain in the coupled stroke does not come from the A+B overlap at equal full currents; at the stroke's own currents (incoming phase low, outgoing phase in its tail, all four phases) the first all-phase pass favours alternating (24.95 against 22.15 N·m at base). Why the two differ is not yet checked.
- `img/flux_direction_steps.png`: a hand sketch from the pole pattern, not an FE result: the back-iron flux direction with one phase on at a time, for each pattern. Grouped reverses the back-iron flux 12 times per electrical cycle, alternating 20 times, so alternating poles likely carry more back-iron iron loss. It ignores phase overlap and the rotor's own flux. The iron loss of both patterns is not yet computed.
