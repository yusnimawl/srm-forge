# M01-r53 · The drive fires late and backs off too early

**The 25.37 kW gap is primarily missing positive torque.** The switched
bridge is still returning energy during much of the intended drive
window. Once current rises, the sampled PI requests less voltage than
the ideal limiter. Raising the carrier alone does little to fix either.

[Power accounting](gap.csv) · [Timing](../m01-r51/README.md) · [67 controls](screen.csv) · [Static fields](profile.csv) · [Forecast](forecast.csv) · [Manifest](manifest.json)

![Power components, clock lag, voltage screening and forecast](diagnosis.png)

## Owner decision

I recommend **one encoder-timed, current-limited single-pulse pilot**.
Keep the 20 kHz supervisor and use hardware compare events for the
phase edges. Test the current clamp explicitly. Hold other offsets,
window extensions and M02. No new coupled experiment has run.

## What the records establish

| At 295 V loaded and 18,961.8 rpm | Ideal limiter | Switched window 1 | Switched window 2 |
| --- | ---: | ---: | ---: |
| Mean electromagnetic torque, N·m | 17.713 | 4.934 | 4.912 |
| Gross conversion, W | 35,172.0 | 9,798.0 | 9,753.8 |
| Adjusted shaft estimate, W | 34,858.2 | 9,509.2 | 9,465.6 |
| Peak phase current, A | 125.29 | 68.39 | 68.32 |
| Maximum phase RMS, A | 79.94 | 32.44 | 32.43 |

The two [switched windows](../m01-r50/README.md) miss 30 kW even before
shaft deductions. Phase B and the phase D diodes failed settling.
The iron estimates exceed their fit ranges. M01 remains open. Neither
a different control law nor a complete 10 s rating has been verified.

## Where the watts went

Use the ideal 720-step terminal loop and both 50 ns switched windows.
Partition each phase at the **original** 17.5° and 48.1667° crossings.
Inside the window first price both currents at +295 V, then substitute
the actual voltage states. Positive entries increase the shaft gap.

| Term averaged over both windows | Difference, kW |
| --- | ---: |
| Less integrated current inside the intended pulse at the common rail | +34.317 |
| Return state inside that pulse, 590 V rail difference | +5.634 |
| Freewheel inside that pulse, 295 V rail difference | +0.895 |
| Two device drops inside the pulse | +0.137 |
| Ideal voltage curtailment inside the pulse | −0.946 |
| Signed terminal work outside the pulse, including less energy returned | −13.086 |
| Smaller winding resistance loss | −1.558 |
| Stored energy, field vs loop, closure and shaft deductions combined | −0.023 |
| **Adjusted shaft gap** | **25.371** |

[Each window closes](gap.csv) to within 1 µW of its reported difference.
The 34.317 kW current term already contains feedback from gate timing.
The terms depend on the chosen accounting order. Adding estimated
controller gains to this ledger would double-count effects.

## Demagnetization and torque

[Positive torque](signed.csv) contributes 9,953 and 9,913 W.
Negative torque subtracts 155 and 159 W. Even eliminating it at
unchanged positive torque leaves a gap above 20 kW. Returned electrical
energy includes stored field energy and cannot be called braking power.

## Why current falls short

At intended turn-off, ideal phase current averages 111.52 A, versus
31.52 A switched over [252 complete pulses](linkage-50.csv). Mean
linkage falls from 98.35 to 59.44 mWb·turn. The switched phases
actually start the intended pulse with 3.24 mWb·turn **more** linkage.

| Mean contribution to the 38.91 mWb·turn end gap | mWb·turn |
| --- | ---: |
| Initial linkage difference | −3.237 |
| Return command during intended excitation | +44.472 |
| Freewheel | +2.781 |
| Semiconductor voltage drops | +0.539 |
| Ideal pulse curtailment | −0.995 |
| Winding resistance difference | −1.322 |
| Open-phase complementarity and endpoint integration | −3.330 |

The negative rail is a candidate voltage. When the diode blocks,
terminal voltage can differ. The last row retains that difference
using actual linkage and current. The [100 ns record](linkage-100.csv)
provides a second grid. See [electrical partition](partition.csv).

## Timing and available voltage

The [independent audit](../m01-r51/timing.csv) found 512 transitions.
Sampling adds 2.857° mechanical on average. The 50 µs latch adds 5.689°.
Applied duty is 8.545° late, or 51.27° electrical. Effective gate lag
is 8.591° including the assumed 600 ns rise and 200 ns fall delays.

The [ideal trace](ideal.json) needs 78.522 mWb·turn of terminal voltage
integral in the intended pulse. A perfectly aligned +293 V for 269.55 µs
offers 78.977. Phase D alone needs 79.100. There is little voltage
headroom even before current limiting and timing errors.

## The PI is different from the ideal limiter

The ideal limiter applies the rail until current reaches the limit.
With zero integrator, the frozen proportional gain of 3.395 V/A
commands full voltage only below 38.40 A. At 100 A it asks for about
86 V. The integrator resets outside the pulse and freezes at saturation.

Full duty was requested for about 59% of enabled samples on the saved
low-current path, but only 13% when fed the ideal current. With perfect
latch timing the same sampled PI still leaves a large deficit. Compensating
for the delay alone cannot reproduce the ideal voltage schedule.

## Controls screen

Replay the [registered cases](../../../../../examples/converter/r53/cases.csv)
on both recorded current paths. The following signed errors use the
ideal current. Positive means too little commanded voltage during
excitation or too much after turn-off. Units are mWb·turn.

| Control | Pulse deficit | Excess in 100 µs after off |
| --- | ---: | ---: |
| Frozen 20 kHz PI | 74.55 | 25.51 |
| Ideal bridge drops and propagation, same feedback | 73.39 | 25.87 |
| Zero latch latency | 57.64 | 8.60 |
| 5 µs / 25 µs latch | 60.22 / 66.26 | 11.13 / 17.25 |
| Advance turn-on alone by 8.545° | 34.06 | 25.51 |
| Advance turn-off alone by 8.545° | 76.83 | 2.02 |
| Predict 75 µs ahead with PI | 36.40 | 2.02 |
| Predict ahead and double proportional gain | 27.40 | 2.31 |
| Full pulse with frozen timing | 44.02 | 44.44 |
| Full pulse with immediate sampled command | 14.52 | 14.94 |
| Predict ahead with full pulse | 7.18 | 3.55 |
| Continuous angle, full pulse, physical drops and propagation | −0.09 | −0.07 |
| 4,096-count compare, uncompensated full pulse | 0.17 | 0.22 |
| Compensated compare, unrestricted | −0.32 | −0.16 |
| **Compensated compare, 125.29 A clamp** | **6.17** | **−0.17** |

The clamped case has 11.42 mWb·turn 95th-percentile absolute error.
The unrestricted case has smaller error but no current protection.
The ideal trace holds 125.29 A flat, so it can hold the simulated
clamp on longer than a freely evolving current would.

## Which clock matters

| Rate | PWM only | ADC only | Control only | All three, one-cycle latency | Predictive full pulse |
| --- | ---: | ---: | ---: | ---: | ---: |
| 20 kHz | 74.55 | 74.55 | 74.55 | 74.55 | 7.18 |
| 40 kHz | 75.00 | 74.55 | 67.45 | 62.72 | 3.34 |
| 80 kHz | 75.63 | 74.55 | 63.81 | 57.22 | 1.55 |
| 100 kHz | 75.93 | 74.55 | 63.16 | 56.46 | 1.20 |

Single-clock changes retain the other rates and 50 µs latency.
Faster aligned ADC samples alone leave the values consumed unchanged.
A faster controller can reuse a stale current while updating angle.
Synchronous cases assume the calculation fits 50, 25, 12.5 or 10 µs.

## Control interactions

Using 1,024 encoder counts gives 75.61 versus 74.55 with 4,096,
16,384 or exact angle at the displayed precision. Sampling ADC at
the valley while retaining the control instant gives 68.02. Moving
both to the valley gives 75.15. These are schedule sensitivities.

Halving, doubling and quadrupling proportional gain give 86.68,
65.23 and 58.85. Removing integral action gives 74.93, quadrupling
it gives 73.42, and disabling anti-windup gives 74.26. The 0–100%
physical duty bounds stay in force. Single-pulse bypasses PI.

At 50 µs latency, prediction and single-pulse separately reduce
deficit by 38.15 and 30.54. Together they reduce it by 67.37.
The [interaction](interactions.csv) is 1.31, rising to 12.37 at zero
latency with the same fixed lead. A fixed advance can overcompensate.

## How to interpret the screen

All **4,140,000** frozen per-phase gate values and all sampled requests
match the archived bridge on 50 and 100 ns grids. The [screen](screen.csv)
also reports commanded in-pulse work on prescribed currents. This
cannot predict a new current, protected peak, torque or shaft power.

On the observed path the frozen command supplies 31.72 mWb·turn.
On the ideal current path it supplies only 3.97. Changes in feedback
therefore matter. Only a coupled run can assign causal recovered
shaft watts to a control change. No rejected magnetic fit is used.

## Computational decision

48 matched static solves reduced field time from 82.68 to 58.14 s,
**29.7%** with the same 326 Newton iterations per method. The six
additional pairs saved 30.1%. Weighted by r50 costs, this projects
29.2% off run time. Full campaign speed remains unmeasured.

| Four-offset scenario, cumulative seconds | Unchanged | Half the projected saving | Projected |
| --- | ---: | ---: | ---: |
| 32 pitches, mean pace | 156,752 | 141,091 | 125,430 |
| 32 pitches, slow pace | 161,169 | 144,922 | 128,676 |
| 42 pitches, mean pace | 200,054 | 178,251 | 156,448 |
| 42 pitches, slow pace | 206,089 | 183,471 | 160,853 |

The [forecast](forecast.csv) preserves the r50 repair and replay reserve.
It applies to the old command only. A changed trajectory needs new
coverage and cost measurements. The [diagnostic ledger](cost.json)
charges 346.14 of 7,200 s, bringing M01 to 38,540.71 of 180,000 s.

## Proposed next coupled experiment, pending owner approval

One zero-offset spinning start through 2.425 ms at the same H point.
Use the registered **compare_clamp** schedule, 20 kHz supervision,
4,096 counts, half-count and propagation compensation, 125.29 A
asynchronous trip with 1 A hysteresis, and no PI inside the pulse.

Cap at 3,600 s. The r50 slower pace implies about 2,512 s before
new-path repairs. Keep direct placement and independent checks ahead
of every replay. Stop on unsupported states, numerical failure,
a 170 A peak violation or the cap. Retain the 1.27 A guard.

Compare the last 1.05 ms against [r48](../m01-r48/README.md) on both
fine grids. If conversion does not improve beyond 50 W on both or
the pulse deficit fails to shrink, stop this direction. Otherwise
return for review. This short test cannot establish a 30 kW pass.

[Reconciliation, method limits and reproduction](methods.md)
