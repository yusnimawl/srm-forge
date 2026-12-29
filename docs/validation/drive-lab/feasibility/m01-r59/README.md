# M01-r59 · The unchanged encoder command settles above 32 kW in the loss model

**32.024 and 32.034 kW adjusted shaft** across successive 36-pitch windows at 295 V and 18,961.8 rpm.
The lower of four window and grid estimates is 32.023 kW. The final 50 ns result gives 4.58 kW/kg active.
The simulation clears 30 kW under the loss assumptions. A conservative physical shaft pass remains unresolved.
[Power](power.csv) · [Shaft ledger](ledger.csv) · [Devices](devices.csv) · [Convergence](settled.json) · [Manifest](manifest.json)

![Convergence through pitch 147](trend.png)

Dashed lines mark the 30 kW minimum before deductions, ideal mean turn-on linkage and the 125.29 A trip.
This is the protected single pulse from [r54](../m01-r54/README.md) after a spinning zero-current start.
The [ideal limiter](../m01-r8/reference.json) gave 34.858 kW adjusted. The [original sampled PI](../m01-r50/README.md) missed the target.
These outputs differ. No equal-output loss or smoothness ranking follows.

## Registered windows

| Pitches after 2.425 ms | Step | Converted W | Adjusted W | Peak switch A | Highest switch RMS A |
| --- | ---: | ---: | ---: | ---: | ---: |
| 75–111 | 50 ns | 32,330.63 | 32,023.71 | 115.25 | 63.41 |
| 75–111 | 100 ns | 32,329.95 | 32,023.03 | 115.33 | 63.40 |
| 111–147 | 50 ns | 32,341.23 | 32,034.25 | 115.28 | 63.43 |
| 111–147 | 100 ns | 32,340.79 | 32,033.81 | 115.39 | 63.43 |

Both intervals cover 20 carrier bins. The clock and currents run continuously through six revolutions per interval.
At 50 ns final torque ranged from 11.529 to 20.197 N·m around a 16.287 N·m mean. The peak-to-peak swing was 53.2% of mean.
[Last pitch](pitch.csv) · [Every steady command and effective gate transition](edges.csv) · [Phase extrema and times](settled.json)

## Electrical checks

Peak 115.40 A or less and switch RMS below 63.44 A meet the modeled 170 and provisional 100 A screens.
Phase RMS stayed below 11.06 A/mm² at equal branch sharing over the 36-pitch windows, against 20 A/mm².
The clamp never fired. Explicit switching includes ripple. There is no second analytical ripple allowance.
At 6.9999 kg and 18,961.8 rpm the nominal mass and speed checks hold. No tolerance or overspeed allowance has been demonstrated.

## Power and uncertainty

Net bridge input was 34,220.23 W in the final 50 ns interval. Device conduction took 416.68 W and winding DC heat 1,462.42 W.
Storage decreased at 0.09 W equivalent. Subtracting 210.34 W iron, 69.49 W high cutting allowance and 27.14 W drag gives 32,034.25 W.
The final margin disappears with a further 2,034 W shaft debit. Holding everything else fixed, iron plus cutting would need to rise to 8.27 times the estimate.
That break-even factor is a sensitivity. There is no verified bound on material, AC winding, manufacturing or physical converter error.

[Regional sampling](iron.csv) used the [10JNEX900 fit](../../../../../src/srmcore/materials/data/10JNEX900.json) over 0.2–1.3 T and 50–20,000 Hz.
77.9% of estimated iron loss comes from samples whose peak vector magnitude exceeds 1.3 T. The in-range fit error cannot bound that portion.
The [JFE catalogue](https://www.jfe-steel.co.jp/products/denji/catalog/f2j-001.pdf) is sinusoidal material evidence. Switched minor loops and cut edges still need validation.
Resampling at 64 instead of 128 points per pitch changed the final estimate by 3.49 W. This tests resampling only.

## Bridge, pack and heat

Bridge input averaged 116.00 A at 127.36 A RMS. A constant-current source would leave 52.59 A RMS to the link capacitor, about 2.77 W per mΩ ESR.
Incoming and returned power were 47.841 and 13.620 kW. No pack current or regeneration acceptance follows without the source and link model.
The loaded bus is fixed. Real SiC switching energy, dynamic drops, sensor latency, junction temperatures, hot-start boost and recovery remain open.
These two short steady windows cannot certify 10 s boost or the separate continuous 120 km/h requirement.

## Numerical checks

Between windows the worst changes were 10.85 W, 0.066 A peak and 0.051 A RMS. Grid differences stayed below 0.70 W, 0.145 A peak and 0.009 A RMS.
Timing stayed below 100 ns and energy residual below 0.008 W. [Carrier origins](offsets.csv) gave identical gates and voltages.
[4,056 displaced probes](checks.csv), [53 occupied extrema](freeze.json) and [672 finer probes](additional-checks.csv) passed.
The closest finer probe was 249.581 W against the 250 W torque-equivalent limit. The 1.27 A local guard remained active.

[Field refinement](refinement.json) halved placement spacing from 10 to 5 µs over the last mechanical revolution.
Changes stayed below 0.090 W, 0.0011 A peak and 0.0009 A RMS. This checks interpolation on the same spatial mesh.
External reference errors remain 15% for aligned inductance and peak linkage and 19.2% for peak torque versus a 10–15% target.
No claim of physical prototype accuracy follows.

## Control decision

The [local sensitivity screen](gradient.csv) differentiates the full coupled tangent and endpoint-corrected flux work with the occupied diode sets.
Earlier turn-on and later turn-off both favor longer excitation. Earlier turn-on ranks slightly higher on both grids and in both windows.
A full 4,096-count encoder increment is 0.7725 µs. The differential result leaves the 1.27 A neighborhood long before that, so no finite power gain is inferred.
[Next bounded test](../../../../../examples/converter/r60/plan.json) advances turn-on one count from the settled state. Keep turn-off, the clamp, geometry and winding fixed.

## Reproduction

The [registered batches](../m01-r58/README.md) continued with `examples.converter.r57.run` under the resource guard on CPUs 8–15.
The same guard ran `r57_loss`, `r58_envelope`, `r59.refine` and `r59.screen` within examples.converter. Total cost is 90,633.52 of 180,000 s.
Run `python -m examples.converter.r57_report 59 batch-08 78 --loss loss-09` on the saved archive, then modules `examples.converter.r59.report` and `examples.converter.r59.wave`.
Public tests independently recompute acceptance metrics without dispatch. No M02 or hardware activation.
