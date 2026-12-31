# M01-r60 · One encoder count earlier brings the current clamp into play

**34.065 kW conditional adjusted shaft** in the last three pitches at 50 ns. The preceding three gave 33.845 kW.
That 221 W rise exceeds the 50 W settling criterion. Keep [r59](../m01-r59/README.md) as the settled result.
The advanced pulse has potential. This short transient cannot establish sustained output or a new maximum.
[Ledger](ledger.csv) · [Plot data](pitches.csv) · [Clamps](clamps.csv) · [All devices](windows.json) · [Manifest](manifest.json)

![Conversion, peak current and change in stored energy](trend.png)

## What changed

At pitch 147 the [registered controller](../../../../../examples/converter/r60/plan.json) began excitation 0.08789° mechanical earlier.
Turn-off, 125.29 A comparator, 1 A hysteresis, 20 kHz supervisor, H-7.0, 295 V and 18,961.8 rpm stayed fixed.
The first 79.9493 ms and the phase currents, flux and absolute time at handover come from the verified [baseline](../m01-r59/README.md).
The two grids each continued from their own state. Pitch numbers count from 2.425 ms.

| End pitch | 50 ns mean conversion, W | Peak A | Stored energy rate, W | Grid spread, W |
| ---: | ---: | ---: | ---: | ---: |
| 150 | 32,709.6 | 117.88 | 169.7 | 5.0 |
| 153 | 33,473.1 | 121.38 | 161.2 | 7.0 |
| 156 | 34,154.7 | 124.39 | 141.7 | 27.8 |
| 159 | 34,377.4 | 125.38 | 53.6 | 18.2 |

## What the clamp changed

Five interventions on B and C withheld 3.555 mWb·turn of terminal volt-seconds on the fine grid in three pitches.
The upper gate opened for 12.05 µs total. The coarse grid gave 12.5 µs. This is a voltage comparison on recorded currents.
Neither the resulting current nor the shaft gain with a different threshold follows from those volt-seconds.
Peak stayed below 125.40 A, single-pitch switch RMS below 69.47 A and phase density below 12.14 A/mm².

## Timing audit

The [initial rejection](rejected-100.json) survived in the archive. Both grids had 1,322 transitions and passed phase-by-phase.
At [85,989,800 ns](ties.json) B turned off and C resumed on the same coarse tick. The original check sorted observations by phase.
Continuous predictions put C first. The delays were 83.95 ns on C and 1.01 ns on B. Neither phase was late beyond the limit.
The new check lets only simultaneous observations change order. It verifies phase, state, count and individual deadlines across the full history.

[Reconstruction](events-100.json) · [Fine grid](events-50.json) · [Replay](replay-15.json) · [Carrier origins](offsets.csv).
No FE cells changed during recovery. All four carrier origins gave identical gates and voltages on both grids.
The production C implementation also matched the independently generated commands. Actual hardware delay remains unknown.

## Numerical and loss limits

[694 probes](checks.csv) include four torque-equivalent misses. Two rounds of local subdivision replaced the failed intervals.
All final children passed. [Block checks](blocks.csv) remained within 0.813 A local displacement and 0.008 W energy residual.
The last fine window subtracts 213.62 W iron, 71.15 W cutting allowance and 27.14 W drag. [Material extrapolation](iron.csv) remains.
The link is stiff. Physical power, SiC losses, pack, hot-start and continuous thermal capability remain unresolved.

## Next control comparison

[Test 135 A](../../../../../examples/converter/r61/plan.json) with identical timing, leaving 35 A nominal headroom to the 170 A device limit.
A 9.71 A change is roughly the peak rise over the first nine pitches above the settled baseline. It separates a binding clamp from continued buildup.
Reuse both histories through pitch 156 only after verifying the absence of earlier trips. Compare 156–159 first. Stop on failed guards.
Allow up to 12 more pitches under a 6,200 s cap. No claim of a safe hardware trip setting follows.

## Reproduction

Run guarded modules in examples.converter.r60 in order — run, diagnose, recover, screen, report.
The first two reproduce the rejected ordering. Recovery uses cached fields only. The last module reads local receipts and waveforms.
[Trial](advance-13.json) · [Inspection](events-14.json) · [Replay](replay-15.json) · [Screen](advance-screen-16.json).
Total charged is 94,922.28 of 180,000 s. No hardware activation or M02.
