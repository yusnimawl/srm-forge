# Bike drive at 5,304 r/min, 22 December 2026

**Both frozen designs miss 30 kW at the tested controls.** The 12:1 Bike point
requires 54.01 N·m at the shaft. At 300 V, Open slot gives 32.62 N·m and
Field cut 32.26 N·m. The higher bus recovers less than 0.2 kW.
Keep Open slot as the power reference. Field cut saves 188 g of active mass.

## How much power was demonstrated?

| Loaded link | Design | Shaft kW by field torque | Shaft kW by flux loops, 360 / 720 | Gap to 30 kW | Device A | Peak phase RMS A/mm² |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 300 V gate | Open slot | 18.117 | 18.100 / 18.101 | 11.883 | 169.953 | 13.43 |
| 300 V gate | Field cut | 17.916 | 17.897 / 17.898 | 12.084 | 169.834 | 13.43 |
| 355 V reference | Open slot | 18.293 | 18.260 / 18.261 | 11.707 | 169.953 | 13.40 |
| 355 V reference | Field cut | 18.105 | 18.069 / 18.071 | 11.895 | 169.834 | 13.40 |

Each row starts at the best converted power found on that independent-phase map's firing
grid. The subsequent field solve uses that machine's own four currents. At these controls
the weaker machine misses 18.00 kW on 300 V and 18.25 kW on 355 V.
The brackets apply only to tested strokes. A better firing schedule may exist.

## What limits the low-speed point?

The phase-current controller clamps for 40–41% of phase steps at the four original pulses.
The winding RMS screen of 20 A/mm² has room. The 170 A device screen has under 0.17 A
left after modeled ripple. Raising the RMS ceiling alone cannot remove the device constraint.

Adding 55 V and retuning gains 176 W on Open slot and 189 W on Field cut.
This comparison changes firing angles as well as voltage. The [independent-phase maps](screen.json)
lose 1.406–1.432 kW of converted power when each phase ceiling falls 10% with timing reoptimized.

The evidence points toward the phase-current ceiling at this speed. The smaller voltage
effect is measurable in the model. The 90% current test has only map support, so this
diagnosis remains provisional. No saturation or thermal conclusion follows.

## At equal output, which design costs less to drive?

| V | Target kW | Design | Actual shaft W | Winding W | Iron W | Drag W | Total loss W | RMS variation N·m | Peak-to-peak / mean |
| ---: | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 300.0 | 17.75 | Open slot | 17,775.3 | 2,734.7 | 97.3 | 1.9 | 2,833.9 | 2.914 | 33.6% |
| 300.0 | 17.75 | Field cut | 17,774.5 | 2,807.6 | 99.0 | 1.9 | 2,908.6 | 3.076 | 35.5% |
| 355.0 | 18.00 | Open slot | 18,039.6 | 2,764.7 | 102.0 | 1.9 | 2,868.7 | 2.944 | 33.5% |
| 355.0 | 18.00 | Field cut | 18,032.5 | 2,829.5 | 104.0 | 1.9 | 2,935.5 | 3.071 | 35.1% |

Open slot has 74.7 W less modeled loss at 300 V and 66.8 W less at 355 V.
Both have 0.09709 Ω per phase. The lower RMS currents account for 73.0 W of the
300 V difference. On both time grids Open slot has lower DC loss.
The iron model extrapolates above 1.3 T. AC winding and inverter losses are unknown.

## How close are the matches?

The 300 V shaft estimates from torque differ by just 0.85 W. The weakest flux estimate
for Field cut clears the target by only 2.43 W. At 355 V Open slot initially spanned
17,999.14–18,028.64 W. Attempt 08 remains unresolved. Raising the cap from
124.296 to 124.398 A at unchanged timing gave 18,010.20–18,039.58 W.

Each match passes the numerical test in the [method](README.md). These margins are smaller
than the unresolved model uncertainty. Withhold a physical efficiency ranking.
The [separate reference validation](../../../validation-report.md) found 15% gaps for aligned
inductance and peak flux linkage and 19.2% for peak torque against a 10–15% target.

## What the torque-profile paper changes

On Open slot at 300 V, the 30 kW request misses mean electromagnetic torque by 21.39 N·m.
RMS variation is 3.21 N·m. The mean deficit accounts for 97.8% of squared tracking error.
[Lee and colleagues](../../../reviews/2026-12-22-torque-profile.md) give a useful way to measure
both terms. Smoothing that pulse cannot recover the missing mean torque.

## Where to inspect the run

[Controls](controls.json) list the nine completed strokes in order. [Field samples](samples.csv)
give four currents, fluxes, incremental inductances and torque at all 52 positions.
[Results](results.json) include each phase RMS, regional losses, timings, voltage checks
and both estimates from the dense integrations. Full traces remain on the runner.

## Review point

Ten attempts used about 65 minutes of the 150-minute compute allowance, excluding the idle pause.
Attempt 05 ended by signal during the first pass.
The retry used identical controls. A queue pause followed when four trace files counted
as attempts. The resumed run used only the remaining four slots. No further speeds,
topology changes, thermal work or supplier release follow without review.
