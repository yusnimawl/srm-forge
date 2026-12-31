# M01-r56 · Mean conversion reaches 30.473 kW before shaft deductions

The latest three pitches averaged **30.473 kW**, or 4.35 kW/kg active.
Only 473 W remains above the 30 kW minimum before shaft deductions.
Conversion is still rising by 417 W between groups. Neither a steady shaft pass nor a maximum follows.
[Pitch results](pitches.csv) · [Full windows](windows.json) · [Field checks](checks.csv) · [Manifest](manifest.json)

![Continuing magnetic buildup](trend.png)

The dashed lines show the 30 kW target before deductions, ideal turn-on linkage and 125.29 A clamp.
Numbering starts at the [r54](../m01-r54/README.md) endpoint. [r55](../m01-r55/README.md) covered pitches 1–6.

## Buildup at the unchanged command

| Pitches | 100 ns conversion | 50 ns conversion | Max switch RMS at 50 ns |
| --- | ---: | ---: | ---: |
| 7–9 | 28.957 kW | 28.970 kW | 55.84 A |
| 10–12 | 29.538 kW | 29.555 kW | 56.97 A |
| 13–15 | 30.040 kW | 30.057 kW | 58.02 A |
| 16–18 | 30.466 kW | 30.473 kW | 58.92 A |

Turn-on linkage reached 12.87 mWb·turn at 50 ns. Peak current remained below 106.76 A and phase RMS density below 10.28 A/mm².
No current clamp event occurred. Increasing its threshold would leave these gate decisions unchanged.
[Block checks](blocks.csv) show displacement below 0.696 A, timing below 100 ns and energy closure below 0.007 W.
All 676 independent field probes passed. Maximum linkage error was below 0.053 mWb·turn and torque equivalent below 197 W.

## Carrier offsets for this architecture

The [production bridge](../../../../../src/srmsil/c/sim/srm_converter.c) uses direct off, duty zero for freewheel and duty one for excitation.
Only interior duty reads the triangular carrier to decide a gate. Neither encoder nor asynchronous threshold decisions read it.
Given the same state, these three commands produce the same effective switches and delays at each offset. The next voltage, flux and current therefore agree by induction.
This equivalence requires a fixed absolute encoder and supervisor origin. It does not apply to the earlier sampled PI, an interior duty, or shifting the encoder epoch.

[Four offset replays](offsets.csv) used the C bridge for zero, quarter, half and three-quarter offsets from startup through 11.9178 ms.
All 5,720,544 phase steps across both grids and four offsets agreed exactly in gates and candidate voltage.
[Tests](../../../../../tests/app/test_m01_offsets_r56.py) include freewheel and reject interior duties. Repeat the check over any final trace.
There is no benefit to repeating the same field work at these carrier origins.

## Budget and next measurements

The [receipt](receipt.json) charges 3,579.24 s, taking M01 to 45,262.10 s of 180,000 s.
Continue in guarded three-pitch blocks with unchanged excitation. Save regional flux for rotor, stator, poles and yokes on each new placement.
Check settling, shaft deductions and independent refinement before considering an output claim. Hardware remains offline and M02 excluded.
Executed `taskset -c 8-15 python -m examples.converter.r56.run`. Rebuild tables from the retained traces with `python -m examples.converter.r56_report`.
