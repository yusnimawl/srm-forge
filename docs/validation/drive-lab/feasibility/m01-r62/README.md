# M01-r62 · The earlier pulse reaches 35.961 kW conditional shaft without a trip

**Still building.** The final two three-pitch adjusted means were 35.865 and 35.961 kW on the fine grid.
The 96 W difference exceeds 50 W. Use [r59](../m01-r59/README.md) for the settled case until both longer windows agree.
[Loss ledger](ledger.csv) · [Per pitch](pitches.csv) · [Devices and energy](windows.json) · [Manifest](manifest.json)

![Unsettled 150 A trial](trend.png)

## Separating control from protection

The [150 A test](../../../../../examples/converter/r62/plan.json) kept the one-count advance and every other setting fixed.
Through pitch 168, both pulse histories matched the new command exactly. The [135 A rejection](../m01-r61/README.md) was excluded.
The comparator stayed inactive. No reason to raise it further. Extra command current alone would leave the same gate pattern.
This tests an ideal asynchronous comparator and encoder. It does not qualify a hardware protection threshold.

| End pitch | 50 ns mean conversion, W | 50 ns peak A | Grid spread, W |
| ---: | ---: | ---: | ---: |
| 171 | 35,928.0 | 135.69 | 21.96 |
| 174 | 36,074.2 | 136.81 | 3.59 |
| 177 | 36,186.3 | 137.62 | 18.18 |
| 180 | 36,283.2 | 138.41 | 23.95 |

## Checks

Across both grids the switch peak stayed below 138.62 A and single-pitch switch RMS below 76.31 A. Phase RMS stayed below 13.39 A/mm².
[Eight of 692 probes](checks.csv) required subdivision. All final intervals passed. [Displacement](blocks.csv) remained below 0.896 A.
Energy residual stayed below 0.009 W and delay below 100 ns. [Four carrier origins](offsets.csv) reproduced identical gates and voltages.
The [iron estimate](iron.csv) still relies on out-of-fit samples. Pack, semiconductor losses and temperature remain unresolved.

## Settling test

The [registered continuation](../../../../../examples/converter/r62/settle.json) counts from the firing change at pitch 147.
Ledger rows 30 and 33 correspond to absolute pitches 177 and 180. Full waveform timestamps never restart.
Allow 30 further pitches of buildup. Compare absolute 210–246 and 246–282 with six revolutions and 20 bins each.
Pause on unsupported fields, energy or grid disagreement, device limits, phase density or any clamp intervention.

## Reproduction

Use guarded modules under examples.converter.r62 in order — run, settle in debit150 mode at relative pitch 33, then report.
[Trajectory](receipt.json) and [loss debit](loss-receipt.json) bring total cost to 106,086.55 of 180,000 s.
The last 12 pitches took 4,075 s. At that rate 102 further pitches would take 34,634 s before longer replay and restart costs.
Each batch is capped at 9,900 s. Hardware offline. M02 unstarted.
