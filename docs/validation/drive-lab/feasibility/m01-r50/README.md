# M01-r50 · Zero offset misses 30 kW in both windows

**Stop for owner review.** At the frozen command even gross conversion
is below 9.81 kW. Both switch paths clear the current screens. Phase B
and the phase D diodes fail the settling check. A settled four-offset
M01 rating remains unresolved. No other offset or M02 is queued.

[Power](power.csv) · [Shaft estimates](shaft.csv) · [Devices](devices.csv) · [Drift](drift.csv) · [Field checks](blocks.csv) · [Budget](forecast.csv) · [Manifest](manifest.json)

![Pitch power, phase currents, settling and projected cost](trial.png)

## What changed

Finish the authorized 33 blocks at zero carrier offset. Keep H-7.0,
295 V loaded, 18,961.8 rpm, 125.29 A, 17.5°–48.1667° mechanical,
and 20 kHz carrier, ADC and control. Preserve the spinning
[zero-current start](../m01-r40/startup.csv) and continuous carrier.

The initial 1.375 ms averaged 8.285 kW at 50 ns. Exclude the first
four pitches. Integrate [4 to 36](../m01-r49/window-1.json) and
[36 to 68](window-2.json) at exact fractional endpoints, 16.876 ms
each. Both cover all 20 [carrier bins](pitches.csv).

## Mean output at 50 ns

| Quantity | First window | Second window |
| --- | ---: | ---: |
| Mean electromagnetic torque | 4.934 N·m | 4.912 N·m |
| Minimum to maximum | −3.17 to 11.09 N·m | −3.43 to 11.07 N·m |
| Converted power | 9,798.0 W | 9,753.8 W |
| Estimated iron | 199.7 W | 199.2 W |
| Bearing and windage | 27.1 W | 27.1 W |
| Nominal shaft | 9,571.2 W | 9,527.5 W |
| Additional high laser-cut allowance | 62.0 W | 61.8 W |
| Conditional adjusted shaft | **9,509.2 W** | **9,465.6 W** |

30 kW needs 15.11 N·m mean before deductions. Even the sampled
crest falls short. Removing ripple at fixed mean cannot close this
gap. The [ideal-limiter reference](../m01-r8/reference.json) gave
34,858.21 W adjusted with 15.31 W spread on a different trajectory.

## What limits the result

The command is a ceiling. Phase C peaks at 68.39 A. Of 693 and 690
enabled [control requests](feedback.csv), 405 and 407 demand full
duty. The applied duty matches the previous request throughout.
One 50 µs delay spans 34.13° electrical at this speed.

This points to limited current buildup and the timing of usable
torque. It does not isolate the contributions of voltage, injection
timing and controller dynamics. This trial cannot establish a motor
limit or predict what another command would recover.

## Current screens at 50 ns

| Quantity | First | Second | Screen |
| --- | ---: | ---: | --- |
| Highest switch peak | 68.39 A | 68.32 A | Pass observed, ≤170 A |
| Highest switch RMS | 28.65 A | 28.41 A | Pass observed, provisional ≤100 A |
| Maximum phase RMS | 32.44 A | 32.43 A | Full bridge current |
| RMS winding density | 5.39 A/mm² | 5.38 A/mm² | Pass observed, ≤20 A/mm² |

Use the whole window including off-time for each [device](devices.csv).
The bridge carries total phase current. Assume equal sharing in two
3.011 mm² aluminium paths. See [peak times](peaks.csv) and [5 µs
display samples](waveform.csv). All limits use undecimated data.

## Numerical convergence and settling

| Comparison | Power drift | Worst peak drift | Worst RMS drift |
| --- | ---: | ---: | ---: |
| 100 vs 50 ns, first | 1.86 W | 0.054 A | 0.018 A |
| 100 vs 50 ns, second | 1.03 W | 0.149 A | 0.013 A |
| Windows at 100 ns | 47.12 W | 2.132 A | 0.636 A |
| Windows at 50 ns | 44.23 W | 2.107 A | 0.627 A |
| Required maximum | 50 W | 1 A | 0.5 A |

Both switches meet all three checks. At 50 ns phase B RMS changes
by 0.572 A. Phase D diode D1 and D2 RMS change by 0.627 and 0.623 A.
D2 peak falls from 42.644 A at 7,964.2 µs to 40.537 A at 35,725.2 µs.
The [coarse 200 ns grid](../m01-r48/README.md) lost two notches.

Worst delay error was 99.910 ns at 100 ns and 49.948 ns at 50 ns.
The 32-pitch carrier slip is 23.965 µs. Even at 42-pitch separation,
[two available 22-pitch samples](lag-drift.csv) differ by 2.107 A
peak and 0.959 A RMS. These shorter samples cannot qualify settling.

## Field support

All 4,923 displaced comparisons passed against direct nonlinear
fields on the same 1,248-division mesh. Worst linkage error was
0.0370 mWb·turn and torque error times speed 229.38 W. Minimum
eigenvalue was 301.64 µH. Maximum asymmetry was 1.12 × 10⁻¹⁷ H.

Four 100 ns proposals exceeded 1.27 A at 6,268.9, 16,820.4, 22,619.4
and 28,419.1 µs. Reject each, insert a direct field, check both halves
and replay. Maximum accepted distances were 1.134 A or less on both
grids. The [earlier 2 ms cluster](../m01-r48/cluster.json) stayed covered.

These checks support local interpolation. They do not independently
refine the entire magnetic trajectory or bound every extremum.
Spatial mesh, physical device and timing sensitivities remain open.
No full M01 model acceptance follows from the local checks.

## Energy balance at 50 ns

| Mean W | First | Second |
| --- | ---: | ---: |
| Gross incoming / returned | 20,924.68 / 10,531.44 | 20,712.43 / 10,396.99 |
| Net bridge input | 10,393.24 | 10,315.44 |
| Bridge conduction | 221.95 | 219.38 |
| Phase terminal | 10,171.29 | 10,096.07 |
| Winding DC heat | 344.27 | 337.43 |
| Flux work | 9,827.02 | 9,758.64 |
| Endpoint stored energy change / duration | 29.02 | 4.87 |
| Flux conversion | 9,798.00 | 9,753.77 |

Across both grids and windows the worst balance residual is 0.00211 W
or less. Torque and flux conversion agree within 0.00163 W. Count DC
and bridge losses upstream once. Iron, cutting and drag are separate
shaft estimates. AC winding and SiC switching heat remain unresolved.

Stiff-link current averages 35.23 and 34.97 A. RMS is 43.30 and
43.00 A. With ideal constant source current, a capacitor would carry
25.16 and 25.02 A RMS, about 0.63 W per mΩ ESR. Actual pack ripple,
regeneration acceptance, link storage and thermal margins are unknown.

## How much confidence to put in the losses

Use [4,807 saved placements](sampling.json) with ≤10 µs spacing.
Maximum distance from the nearest 50 ns current vector was 0.068 A
or less. Recover B from the potential gradient in material coordinates.
Use 256 equal-area samples per pole or yoke region on each side.

Interpolate in time and reflect at both endpoints to avoid a false
periodic jump. Apply the repository waveform model at 64 and 128
samples per pitch. [Regional results](iron.csv) change by about 3.6 W
in total. Interleaved spatial half-samples differ by about 13 W.

The loss fits are exceeded in all four regions. Placement spacing
does not resolve every switching edge. Reflection affects hysteresis.
The sampled ranges and cut allowance are sensitivities, not error
bounds. Even taking all shaft deductions as zero leaves a 20.2 kW gap.

## Measured runtime

| [11 attempts](attempts.csv) plus [postprocessing](diagnostic.json) | Seconds |
| --- | ---: |
| 4,763 placements plus four splits | 15,286.03 |
| 4,923 validation fields | 17,648.79 |
| Accepted 100 and 50 ns replays | 481.32 |
| Starts, failed work, guard checks and bookkeeping combined | 542.91 |
| Field loss diagnostic | 58.66 |
| Additional charged / authorized | 34,017.71 / 45,000 |
| Cumulative charged / authorized | 38,194.57 / 180,000 |

Reuse 152 r44 fields. Keep six failed warm starts and retry cold at
identical requests. Charge all interrupted work, including attempt 4.
Separate failed-step and setup timings cannot be recovered from these
receipts. Remaining trial time is 10,982.29 s. No permit remains.

## Four-offset forecast in seconds

| Pitches per window | Mean pace | Slowest full-work block pace | Margin at slower pace |
| --- | ---: | ---: | ---: |
| 32 | 156,406 | 160,823 | 19,177 |
| 36 | 173,727 | 178,791 | 1,209 |
| 42 | 199,708 | 205,742 | −25,742 |

Price each remaining pitch at 526.56 or 546.23 s including observed
repairs and overhead. Credit 68 completed pitches only. Reserve 1,000
additional field pairs and two extra two-grid replays across all four
offsets. The [scenarios](forecast.csv) cannot guarantee convergence.

## Recommendation

**Hold all further trajectories.** At 32 pitches the settling test
fails. At 36 the slower scenario leaves only 0.7% headroom. At 42
future work must get 12.2–15.4% cheaper just to fit. Extending the
zero offset alone to 42 would cost about 10,531–10,925 s before reserve.

If numerical closure remains necessary, benchmark reusing symbolic
analysis across field systems only when the full sparsity pattern and
free nodes match. Keep numeric refactorization and all checks. Target
≥20% total savings. Fields consumed 97% of run time and replay 1.4%.

## Verification

213 focused tests passed, including per-device peak recovery, current
partition, signed energy, the settling failure and the budget. Rebuild
derived tables and the graph offline from this checkout. No solver runs.

```bash
python -m examples.converter.r50.report
python -m pytest -q tests/app/test_m01_records_r50.py
```

The [archive audit](../../../../../examples/converter/r50/audit.py)
rechecks the chain, rescoring frozen comparisons and reintegrating dense
traces. The [loss diagnostic](../../../../../examples/converter/r50/iron.py)
also needs the private placements, runner guards and active authorization.

```bash
taskset -c 8-15 python -m examples.converter.r50.audit
taskset -c 8-15 python -m examples.converter.r50.iron
```

The historical worker commits and plan hashes are in the receipts.
Raw caches stay local. This review does not authorize replay, changes
to the command, additional offsets, M02, merging or deployment.
