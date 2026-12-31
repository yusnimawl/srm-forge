# Failure cluster at 2,018–2,082.733 µs

**Phase A linkage exceeds the 1 mWb·turn limit at both target states.**
The saved segment comparison accepts both projections and overpredicts
phase A by 1.1990 and 1.1885 mWb·turn. Its torque errors are 99.14 and
73.69 W equivalent. [State checks](cluster-fields.csv) · [Model errors](cluster-comparisons.csv)

Neither state lies within the 1.27 A local guard. The published
comparison diagnoses error only. Neither estimate enters replay.

## Current, angle and field

| Time (µs) | Mechanical angle (rad) | A / B / C / D current (A) | Effective gates before → after | Arkkio / virtual-work torque (N·m) |
| ---: | ---: | --- | :---: | --- |
| 2,018 | 4.007092 | 31.575 / 47.769 / 25.848 / 10.306 | 3300 → 3300 | 1.420624 / 1.420280 |
| 2,025 | 4.020992 | 30.886 / 50.178 / 26.369 / 10.282 | 3300 → 3300 | 2.267391 / 2.267290 |

At 2,025 µs the 1,975 µs sample changes applied duty A from 0.86468
to 0.98394. The new off request waits 50 µs. Gates stay at 3300.

All 12 saved fields pass
the r44 ledger and field checks. The Arkkio and virtual-work comparators
differ by at most 0.93 W equivalent. The smallest incremental eigenvalue
is 411.37 µH. [Direct fields and gates](../m01-r44/README.md)

## Training coverage

Both targets share the three trained paths’ angular range. Their current
vectors are 11.20 and 10.86 A from the closest angle-matched center,
compared with the 1.27 A local radius. Both project inside segment 2–3,
with perpendicular offsets of 7.32 and 6.84 A. [Three-path comparison](../m01-r45/README.md)

The 225 kernel training fields end at 1,897.950 µs. At the nearest angles
modulo a rotor pitch, angular gaps are 0.00134 and 0.00363 rad and current
gaps are 17.78 and 19.92 A. Even across all training angles, the nearest
current vectors are 8.38 and 7.08 A away. [Kernel comparison](../m01-r46/README.md)

## Error and guard outcomes

The three-path stored-energy segment passes 1 of 12 states. Seven miss
the linkage limit, with phase A worst in six and phase D at 2,067.017 µs.
At 2,075.000–2,075.600 µs, no current projection is eligible. At 2,082.733 µs,
the current projection is eligible and the linkage iteration fails its
projection guard. Blank error cells represent unscored states.

| Kernel fits across the 12 states | Pass both | Linkage only | Torque only | Both exceeded | Guard failure |
| --- | ---: | ---: | ---: | ---: | ---: |
| Initial, four fits per state | 1 | 5 | 2 | 10 | 30 |
| Regularized, four fits per state | 7 | 12 | 18 | 11 | 0 |

At the two targets, the initial 0.07 rad stored-energy fit fails its
response and iteration guards respectively. The regularized 0.14 rad
stored-energy fit meets linkage with 0.361 and 0.204 mWb·turn errors.
Its torque errors exceed 250 W at 707.93 and 691.89 W equivalent.
The published kernel outputs give the maximum linkage error across phases.

## Reproduce

Run from the checkout with the project Python environment. The script
reads saved data, reports existing model outcomes and recovers signed
phase errors for the scored three-path comparisons at the same states.

```bash
export PYTHONPATH="$PWD:$PWD/src" OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1
python -m examples.converter.r47.cluster
python -m pytest -q tests/app/test_m01_cluster_r47.py
```
