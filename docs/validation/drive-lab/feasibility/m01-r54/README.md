# M01-r54 · Encoder timing recovers 16.56 kW of mean conversion

**M01 stays open.** The 50 ns pilot gave 26.679 kW electromagnetic conversion over the final 1.05 ms.
That is 3.811 kW/kg active and 3.321 kW below the 30 kW shaft minimum even before shaft deductions.
The motor was still building linkage. Maximum sustainable shaft power and power density remain unknown.
[Results](results.json) · [Power](power.csv) · [HIL audit](hil-source.md) · [Manifest](manifest.json)

![Comparison of mean conversion, linkage buildup, phase current and torque](pilot.png)

## Matched time interval, different outputs

Use 1.375–2.425 ms from a spinning zero-current start at 18,961.8 rpm and 295 V. The baseline is [r48](../m01-r48/README.md).
Pulse error is the mean absolute voltage-integral difference from the [720-step ideal reference](../m01-r53/ideal.json), one last complete original pulse per phase.
Both grids clear the 50 W improvement and smaller pulse-error criteria. The controls differ in both placement and within-pulse regulation.
No ripple or loss ranking at unequal output follows.

| Grid | Sampled PI conversion | Encoder conversion | Gain | Pulse error before → after, mWb·turn |
| --- | ---: | ---: | ---: | ---: |
| 100 ns | 10.116 kW | 26.701 kW | 16.585 kW | 48.553 → 0.441 |
| 50 ns | 10.116 kW | 26.679 kW | 16.563 kW | 48.553 → 0.429 |

## What still limits the result

The [pulses](pulses.csv) deliver 78.89 mWb·turn on average at 50 ns, close to the ideal 78.52.
Mean linkage at the [original turn-on angle](angles.csv) rose from 3.97 to 5.13, 5.75 and 6.34 mWb·turn across four occurrences. The ideal starts at 21.93.
The last turn-off mean was 83.78 versus 98.35 mWb·turn. The 15.59 mWb·turn initial deficit already exceeds the 14.57 end deficit.
Further buildup is plausible. Its asymptote and the effect of any future clamping are unknown.

## What changed the gates

[Fixed-current screen](screen.csv) on the full 50 ns trace with the same bridge and propagation delays.
The 125.29 A clamp never operated. At 110, 145 or 160 A every gate stayed identical. At 90 A, 7,690 phase steps changed.
Moving both edges by ±1° kept mean excitation near 269.48 µs. Moving a single edge by one count gave 268.69–270.25 µs.
With 1,024 counts, 556 phase steps changed and mean absolute pulse error rose to 0.610 mWb·turn. These are command sensitivities only.

## Electrical and mechanical gates

The 50 ns window averaged 13.436 N·m. At least 15.108 N·m is needed before mechanical losses.
Across grids, the highest [switch peak and RMS](devices.csv) were below 95.14 and 51.93 A against 170 and provisional 100 A limits.
Phase RMS density reached 9.00 A/mm² assuming equal sharing, below the 20 A/mm² screen. All three remain unresolved for sustained duty.
At 6.9999 kg only 0.1 g nominal mass margin remains. No tolerance, rotor, manufacturing, thermal or pack release follows.

## Power accounting

At 50 ns, 37.528 kW incoming less 9.398 returned gives 28.130 kW net bridge input.
Subtract 0.318 kW fixed conduction drops and 0.904 kW DC winding loss. Magnetic storage increased by 0.229 kW equivalent.
Torque and endpoint-corrected flux work both give 26.679 kW. No switching energy or shaft deductions were assumed.
Actual SiC losses, hot winding, core, drag, bus sag, 10 s delivery and the separate 12 kW continuous road gate remain open.

## Numerical evidence

[260 independent comparisons](checks.csv) passed before use. Maximum linkage error was 0.06572 mWb·turn, torque equivalent 169.40 W or less, minimum eigenvalue 333.46 µH or greater.
[Block records](blocks.csv) show ≤0.658 A displacement against 1.27 A, timing ≤99.80 ns and absolute energy residual <0.007 W.
The two grids and two conversion estimates span 22.16 W or less. Peak and RMS drift across phases and devices were ≤0.164 and ≤0.067 A.
This supports a local pilot. Independent occupied-envelope checks and convergence over settled windows remain outstanding.

## Next decision

Request one unchanged zero-offset continuation for six more pitches, two groups of three to repeat the encoder alignment.
The [pilot](cost.json) used 1,327.38 s, bringing cumulative solver work to 39,868.09 of 180,000 s. Linear pace suggests 1,732 s for six pitches before repairs.
Propose a separate 2,600 s cap. Stop on any guard failure, at the cap or after six pitches. Report drift in aligned linkage, conversion and current and any clamp activity.
If both groups agree within 50 W, 1 A peak and 0.5 A RMS yet stay below 30 kW conversion, prioritize pulse duration next. This is a screening decision only.

## Scope and reproduction

[Methods and commands](methods.md) · [Frozen probes and checks](probes.json) · [Waveform at 1 µs](wave.csv) · [Hardware identity](identity.json)
The installed controller cannot execute this strategy. Hardware timing at speed is unmeasured.
No further coupled run is queued. Owner review precedes any continuation. M02 remains excluded.
