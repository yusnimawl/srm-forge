# M01-r61 · A 135 A threshold raises output but the trip depends on time step

**35.405 kW conditional shaft over pitches 165–168. Reject the next pitch for convergence.**
This is still transient. Keep the [32.034 kW settled estimate](../m01-r59/README.md) as the stronger result.
The 135 A experiment isolated the threshold on the [earlier pulse](../m01-r60/README.md) at 295 V and 18,961.8 rpm.
[Ledger](ledger.csv) · [Pitches](pitches.csv) · [Devices and energy](windows.json) · [Manifest](manifest.json)

![Transient with 135 A threshold through pitch 168](trend.png)

## Same initial conditions

Both grids shared the verified, unclamped history through pitch 156 with the 125.29 A trial.
In pitches 156–159 raising the threshold added 334 W of conversion at 50 ns and 352 W at 100 ns.
These are same-duration changes in electromagnetic conversion. The outputs differ, so no loss or ripple ranking follows.
The last two 50 ns adjusted estimates rose from 35.161 to 35.405 kW, a change well above 50 W.

| End pitch | 50 ns conversion, W | 50 ns peak A | 100 ns peak A | Grid spread, W |
| ---: | ---: | ---: | ---: | ---: |
| 159 | 34,711.4 | 127.44 | 127.67 | 36.64 |
| 162 | 35,143.5 | 130.15 | 130.22 | 15.13 |
| 165 | 35,478.3 | 132.42 | 132.36 | 6.14 |
| 168 | 35,724.5 | 134.20 | 134.05 | 23.64 |

## Limits through pitch 168

All [676 probes](checks.csv) passed. [Displacement](blocks.csv) stayed below 0.896 A, timing below 99.48 ns and closure below 0.008 W.
Peak switch current stayed below 134.20 A. Single-pitch switch RMS stayed below 74.10 A and phase density below 12.99 A/mm².
Subtracting 218.84 W [iron](iron.csv), 73.15 W cutting and 27.14 W drag gives 35,405.38 W in the last fine window.
Material extrapolation, dynamic SiC losses, loaded pack response and thermal duty remain open.

## Why the next pitch failed

The common placement predicted a phase C trip near B turn-off. The [100 ns trajectory](trip-18-rejected-100.json) left the 1.27 A neighborhood.
[Shortening placement intervals](grazing-19-rejected-100.json) exposed a second problem. A pending 600 ns re-enable was lost between 500 ns placements.
The [fine grid](split-21-rejected-50.json) also failed support. The [placement fix](../../../../../examples/converter/r61/pending.py) retains delayed edges.
The correction only guides field placement. The unchanged C converter checks every effective gate again.

[Separate placements](split-checks.csv) needed ten local subdivision failures among 211 probes. Final cells passed.
Both [replays](split.json) stayed within 0.896 A and 85 ns, with energy residual under 0.031 W and identical [carrier origins](offsets.csv) per grid.
[50 ns](approach-50.csv) peaked at 135.063 A and tripped. [100 ns](approach-100.csv) peaked at 134.886 A without tripping.
[Pitch 169](comparison.json) disagreed by 78.87 W, 0.810 A RMS and 25.83 A peak on phase C diode D1. The switch peak gap was only 0.18 A.

## Next test

Keep timing fixed and [test 150 A](../../../../../examples/converter/r62/plan.json) with 20 A nominal peak headroom.
Peak increments fell from 2.71 to 2.27 to 1.78 A per block. Continuing that decay at ratios 0.79–0.84 would add about 7–9 A.
That arithmetic motivates separating protection from a marginal trip. It cannot predict actual peaks or establish a safe hardware setting.
Reuse history through 168 only after checking both grids against the new command. Exclude pitch 169. Cap the next 12 pitches at 6,200 s.

## Reproduction

Use guarded modules under examples.converter.r61 in order — run, extend, grazing, split for ledger135, split for split and pending, then report.
The rejected attempts are retained alongside the [accepted trajectory](higher-17.json), [loss calculation](ledger135-20.json) and [diagnostic](pending-22.json).
Total charged 101,984.21 of 180,000 s including unsuccessful work. Hardware offline. M02 unstarted.
