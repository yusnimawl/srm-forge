# Full-accuracy coupled check, four study H designs (2026-12-19)

`examples/coupling_check.py` at the `full` mesh, srmapp 0.27.0, srmcore 0.8.0, LattePanda, one design at a time (`run.sh`, 09:09 to 11:18 WIB, all four exit 0, 1732 to 2141 s each). Designs: the four lightest study H stacks that clear 1.12 on screening at both points (`picked.json`). Each design is evaluated on the full map (its own winding choice), then the coupled stroke runs at base speed (peak torque) and at top speed (peak power), asking 100 % of the need. Goal value = envelope torque at base (power at top) x (1 + EM coupling change), as the study builds it. Files per design: `*-full.json`, `*-full-calls.jsonl`, `*-full.log`, the screening and full setup files.

## Result

All four settle at full strength at both points and pass 1.12 at both points on the full map.

| Design | Poles | Mass kg | Stack mm | Winding (turns, paths, A) screening / full | Goal base, screening / full | Goal top, screening / full | Coupling base, full | Coupling top, full | Passes base / top |
|---|---|---|---|---|---|---|---|---|---|
| 33c2faff1cb9-s0 | 8/6 | 9.04 | 78.1 | 59, 2, 129.4 / 133.3 | 1.128 / 1.163 | 1.423 / 1.440 | -1.5 % | -6.5 % | 7 / 4 |
| 455f815f7702-s2 | 8/6 | 10.04 | 112.1 | 28, 1, 132.9 / 136.2 | 1.211 / 1.219 | 1.510 / 1.608 | -23.0 % | -10.2 % | 5 / 3 |
| a2a6697625b4-s1 | 6/4 | 10.59 | 90.1 | 29, 1, 136.2 / 137.0 | 1.314 / 1.334 | 1.429 / 1.440 | +4.1 % | -2.1 % | 4 / 3 |
| f9543fb7ac10-s1 | 6/4 | 10.63 | 130.5 | 22, 1, 131.1 / 133.8 | 1.154 / 1.256 | 1.344 / 1.376 | -2.2 % | -4.1 % | 5 / 4 |

- Every goal value is above its screening value: the full map raises the ripple-limited winding current by 0.8 to 3.9 A (0.6 to 3.0 %), and the goals rise with it.
- 33c2faff1cb9-s0 (8/6, 9.04 kg) is the lightest design checked at full accuracy that passes 1.12 at both points (the three lighter stacks, 8.1 to 8.5 kg, fell below 1.12 at base in `../full-accuracy/summary.md`). Its base goal is the smallest margin of the four (1.163).
- 455f815f7702-s2 loses 23.0 % of its base torque to coupling (first pass settles at strength 0.5; mutual asymmetry 70 %, phase RMS currents 56.1 to 61.9 A). It still passes because its uncoupled envelope is large (1.534). Coupled ripple is 0.97 at base and 1.14 at top.
- The 6/4 designs have three phases at equal RMS current (asymmetry under 0.1 %); a2a6697625b4-s1 gains 4.1 % at base from coupling.
- Last pass change at most 0.31 % (limit 0.5 %), flux residual at most 0.94 % (limit 1 %): the 455f815f7702-s2 top point is the closest to its flux limit.
- Time: 1255 to 1552 s for the evaluation, 227 to 375 s (base) and 169 to 229 s (top) for the coupled strokes.

## Not covered

- Heat: no thermal rating in this check (the next record).
- End winding mutual coupling is not modelled (known gap, `docs/coupling-results.md`).
