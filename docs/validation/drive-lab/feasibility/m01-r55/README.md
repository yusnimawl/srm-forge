# M01-r55 · Linkage and power are still increasing

The last three pitches averaged **28.277 kW of conversion**, up 814 W from the previous three.
That is 4.04 kW/kg active. Even before shaft deductions the window falls 1.723 kW short.
The 30 kW minimum and maximum achievable shaft output remain unresolved. Continue the same command.
[Pitch data](pitches.csv) · [Three-pitch results](windows.json) · [Block checks](blocks.csv) · [Manifest](manifest.json)

![Six additional rotor pitches](trend.png)

Dashed lines show the 30 kW minimum before deductions, ideal-reference linkage and the trip setting.
The marker for turn-on linkage averages each phase's latest original firing angle through the indicated endpoint.

## Same spinning start, same clock

Resume [r54](../m01-r54/README.md) at 2.425 ms and integrate six additional pitches at 295 V and 18,961.8 rpm.
Each group of three spans 2,048 counts. Both grids keep their own state and include fractional endpoints.
The 20 kHz supervisor does not overwrite the encoder events. The current clamp never operated.
The 50 ns pitch means rose from 27.190 to 28.537 kW. Mean turn-on linkage rose from 7.19 to 9.42 mWb·turn.

| Group | Conversion 100 ns | Conversion 50 ns | Peak switch 50 ns | Maximum switch RMS 50 ns |
| --- | ---: | ---: | ---: | ---: |
| 1–3 | 27.489 kW | 27.463 kW | 97.60 A | 53.15 A |
| 4–6 | 28.284 kW | 28.277 kW | 99.82 A | 54.57 A |

## Checks and budget

All [342 displaced field checks](checks.csv) passed. Linkage error stayed below 0.050 mWb·turn and torque equivalent below 175 W.
Stored-energy closure was within 0.007 W. Each three-pitch group spanned under 27 W across flux work, torque and grids.
Peak and RMS drift between grids were below 0.101 and 0.085 A. The 1.27 A validity guard remains in force.
[Elapsed time](receipt.json) was 1,814.77 s of 2,600 s. Cumulative cost is 41,682.86 of 180,000 s.

## Next controlled step

Register [up to four further three-pitch blocks](../../../../../examples/converter/r56/plan.json) with a 5,400 s combined cap.
Pause the batch on a failed check, grid disagreement or apparent stabilization for numerical evaluation.
No higher current setting is justified by these peaks. Settled windows, independent refinement and shaft loss checks remain necessary.
The standing M01 authorization supersedes the previous pilot review holds. M02 remains excluded.

## Offline firmware

[The instrumented build](observer.md) compiled for both boards. No new hardware timing or overshoot measurement was made.
The [identity regression](../../../../../tests/sil/test_hil_firmware_identity.py) shows the ignored Python cache no longer changes the source identity.
Physical isolation is unconfirmed. No firmware upload, configuration or active hardware run occurred.

## Reproduction

The executed dispatch was `taskset -c 8-15 python -m examples.converter.r55.run` with the registered private case and service interlocks.
The [runner](../../../../../examples/converter/r55/run.py) refuses a second dispatch against a completed receipt.
Use `python -m examples.converter.r55_report` with the original trace archive, or inspect the published CSVs without solver access.
