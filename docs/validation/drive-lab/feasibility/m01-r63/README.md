# M01-r63 · 36.24 kW in the settled model, physical lower bound unresolved

**Best settled switched result tested is 36.243 kW adjusted, or 5.18 kW/kg active.**
The lowest estimate in eight numerical comparisons clears the 30 kW minimum by 6.235 kW.
The available evidence cannot place a conservative physical lower bound above 30 kW. Keep M01 open for owner review.
[Verdict](verdict.json) · [Power](power.csv) · [Loss ledger](ledger.csv) · [Devices](devices.csv) · [Manifest](manifest.json)

![Shaft estimates, last pitch currents and torque](waveform.png)

## Decision needed

I recommend freezing this control candidate and retaining the 30 kW requirement.
The most direct missing evidence is a calibrated hot operating-point record for this winding and bridge, with shaft torque,
speed, bus voltage, currents, command and effective gate timing, and uncertainty. It would test the combined error.
If no such evidence exists, the owner can decide whether to close this study as a conditional simulation with physical acceptance open.

## What changed the result

| Control at 295 V loaded and 18,961.8 rpm | Adjusted shaft | Interpretation |
| --- | ---: | --- |
| [Original sampled PI](../m01-r50/README.md) | 9.47–9.51 kW | Observed zero-offset shortfall. Some current checks failed to settle. |
| [Archived ideal limiter](../m01-r8/reference.json) | 34.858 kW | Different ideal control assumptions |
| [First settled encoder pulse](../m01-r59/README.md) | 32.034 kW | 125.29 A trip, inactive |
| [One count earlier](../m01-r60/README.md) | 34.065 kW | 125.29 A trip, five interventions, transient |
| [Same advance](../m01-r61/README.md) | 35.405 kW | 135 A trip, transient. Following pitch rejected. |
| [Same advance with 150 A protection](../m01-r62/README.md) | **36.243 kW** | Two settled windows, comparator inactive |

The new command recovers 4.209 kW against the first settled pulse. It exceeds the ideal reference by 1.385 kW under different controls.
A longer excitation interval lets current build. The 150 A setting is a protection threshold and never fired.
Raising it further alone would leave the gates unchanged. No global optimum is established.
Delivered outputs differ, so the table supports no comparative ranking of ripple or losses.

## Machine and control

[H-7.0](../m01/manifest.json) is the same four-phase 8/6 machine, 59 turns per pole, two parallel aluminium paths and 59.667814 mm stack.
The 6.9999 kg nominal mass leaves 0.1 g before 7 kg. Speed is 1,038.2 rpm below 20,000. Manufacturing margins remain unverified.
[Registered control](../../../../../examples/converter/r62/plan.json) uses 4,096 counts, 17.29990° to 48.09997° mechanical after compensation.
The 20 kHz supervisor, ADC and carrier remain. Encoder events and an ideal 1 A hysteresis comparator determine gate commands.

[Spinning zero-current startup](../m01-r54/README.md) and the first 147 pitches after 2.425 ms use the original encoder pulse.
Turn-on then advances 0.08789°. The accepted histories before the higher trip threshold were verified unclamped and gate-identical.
This is a continuous running handover. A fresh start under the final controller alone has not been established.
Both grids independently evolve all four currents with coupled flux inversion and assumed 600 ns rise and 200 ns fall delays.

## Convergence

| Absolute pitches | Grid | Conversion W | Adjusted shaft W | Mean DC link A | Closure magnitude W |
| --- | ---: | ---: | ---: | ---: | ---: |
| 210–246 | 50 ns | 36,568.36 | 36,237.81 | 132.814 | 0.00153 |
| 246–282 | 50 ns | 36,573.69 | 36,243.11 | 132.835 | 0.00161 |
| 210–246 | 100 ns | 36,566.04 | 36,235.49 | 132.805 | 0.00811 |
| 246–282 | 100 ns | 36,569.81 | 36,239.23 | 132.821 | 0.00807 |

[Successive windows](settled.json) span six revolutions each and all 20 bins. Worst shifts were 5.34 W, 0.131 A peak and 0.027 A RMS.
Grid differences stayed below 3.90 W, 0.232 A peak and 0.026 A RMS. Limits are 50 W, 1 A peak, 0.5 A RMS and 5 W residual.
The [four carrier origins](offsets.csv) matched exactly. Only full-on and off occur, so changing carrier phase cannot change the next gate.
That equivalence applies only to this controller. [Earlier 200 ns rejection](../m01-r48/README.md) still stands.

## Field validation

[5,898 displaced comparisons](checks.csv) beyond pitch 180 include 76 misses replaced by subdivision. Final intervals passed.
All [81 frozen occupied states](freeze.json) passed direct nonlinear checks. Worst torque-equivalent difference was 92.15 W or less.
[Final revolution](refinement.json) at 5 instead of 10 µs needed 708 probes with 21 misses before subdivision.
Conversion changed by less than 0.031 W, peak by 0.00074 A and RMS by 0.00102 A. The 1.27 A support limit held throughout.

The closest accepted primary probe was 249.75 W against 250 W. The largest full-trace current displacement was below 0.896 A.
Checks include linkage within 1 mWb·turn, positive incremental response and symmetry. They test the local model on the same mesh.
[External reference](../../../../validation-report.md) gaps are 15% in aligned inductance and peak linkage and 19.2% in peak torque against 10–15%.
Peak error on a different reference cannot be applied as a bound on this motor's mean torque.

## Current and timing

[Per-device data](devices.csv) include both switches and both diodes per phase, conduction fractions, peak, RMS and conduction loss.
Peak switch current was 140.793 A against 170 A. Maximum switch RMS was 77.149 A or less against the provisional 100 A.
Worst phase RMS was 81.56 A or less, giving 13.55 A/mm² or less against 20 with equal sharing across two 3.011 mm² paths.
Ripple is already explicit. Mean electromagnetic torque was 18.419 N·m, with 11.581–24.431 N·m extrema and 69.8% peak-to-peak ripple.

[Gate and command records](edges.csv) and [the final pitch](pitch.csv) preserve full-resolution timing. A and B retained current while C and D reached zero.
The [offline encoder comparison](encoder.csv) covers 1,152 commands across both grids. Waiting for the next 1,024-count edge misses 100 ns on 768.
Scheduling from an earlier count with an ideal 10 ns timer yields under 4.86 ns rounding error at constant speed before sensor error or jitter.
The [HIL observer](../m01-r55/observer.md) remains offline. The emulator cannot drive 1.294 million edges/s under its 400,000 limit.

## Signed power and heat

Last fine window, in watts. Incoming 57,064.01 less returned 17,877.58 gives 39,186.43 net.
Subtract 508.08 modeled bridge conduction and 2,104.59 winding DC heat. Flux work is 36,573.75 with a 0.066 W storage increase.
Torque conversion gives 36,573.69. Subtract 227.16 iron, 76.27 high cutting allowance and 27.14 drag once to reach 36,243.11.
Resistance is 86.410 mΩ per phase at assumed 120 °C. Additional AC winding and switching heat remain unknown.

## Link and pack

At fixed 295 V the modeled link has no voltage change. The final fine window draws 132.84 A mean and 147.85 A RMS.
Instantaneous net current spans −26.73 to 243.15 A. A constant source at the mean leaves 64.93 A RMS to a capacitor, about 4.22 W per mΩ ESR.
The sampled charge excursion of 5.37 mC would imply about 5.37 V per 1 mF with that source, neglecting parasitics.
No additional sag is applied. Pack ripple, regeneration acceptance, junction temperature and thermal duty remain unresolved.

## Why the physical gate is open

The observed 36.235–36.246 kW range tests time step, window and loss sampling. A 17.05% loss of modeled conversion could consume the minimum margin.
Holding other terms fixed, iron plus cutting would have to reach 21.57 times the final estimate to erase the margin alone.
[Regional fields](peaks.csv) exceeded 1.3 T at 710 of 1,024 sites on both spacings. The stator-pole maximum was 3.13 T in the finer sample.
About 80.86% of [estimated iron loss](iron.csv) came from sites above the [10JNEX900 fit](../../../../../src/srmcore/materials/data/10JNEX900.json).

[Local derivatives](local.csv) on both grids give about −3.03 kW/V of extra conducting-path drop and −195 W/mΩ of extra phase resistance.
The loaded bus derivative is about +261 W/V. Rise and fall delays give about −3.37 and +3.30 W/ns respectively.
These are infinitesimal sensitivities on the occupied conduction set. The current derivative reaches 43.76 A/V, so a one-volt extrapolation is unsupported.
There is no measured hot SiC path curve or bound on actual timing, AC winding or material error. Further time refinement cannot supply these.

## Budget and review

147,665.10 of 180,000 compute seconds charged, including stopped attempts. The last 18 pitches took 6,629 s.
At that rate another 72 measured pitches alone cost about 26,515 s. Repeating 63 buildup pitches and refinement would exceed the remaining 32,335 s.
The [disk pause](fine150-33.json) preserved the 60 GB guard. [Verified prefix storage](../../../../../examples/converter/r63/pack.py) recovered 15.4 GB.
[Recovery](fine150-34.json) completed without dropping checks. Boost duration, recovery and 12 kW continuous at 120 km/h remain separate.

## Reproduction

From the repository root, run `python -m pytest -q tests/app/test_m01_decision_r63.py tests/app/test_m01_pack_r63.py` to check public evidence.
With the local archives, run `python -m examples.converter.r63.report && python -m examples.converter.r63.verdict && python -m examples.converter.r63.figure`.
The [settling schedule](../../../../../examples/converter/r62/settle.json) uses pitch 147 as origin, so ledger 99 and 135 mean 246 and 282.
[Blocks](blocks.csv) · [Buildup](groups.csv) · [Trend](trend.png) · [Sampling](coverage.json) · [Refinement](refinement.json)

No merge, deployment or hardware change. M02 at 14,851.2 rpm and 295 V remains a proposed receiving-speed test only. Nothing is queued.
