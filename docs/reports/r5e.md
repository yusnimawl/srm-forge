# Thermal input readings and the Faiz comparison (R5e)

The input record was completed. The Faiz transient failed its acceptance
rule. PR #41 merged on 24 November and PR #43 on 26 November 2026.
This report was reconstructed on 20 December. The later
[Kiyota check](r5e-v4.md) has its own report.

## Goal

Trace each input to a source or an explicit assumption. Compare the 2D
thermal solution with the published 8/6 stator temperature curves.

## What shipped

- [Input sources and corrections](../r5-sources.md), section 9, and the
  [digitised readings](../validation/r5_v0_readings.json).
- [Comparison script](../../examples/faiz_thermal_check.py), [fixture](../../tests/faiz_8_6.py)
  and [saved results](../validation/r5_v2_faiz.json).

## Results

| Check | Recorded outcome | Where |
| --- | --- | --- |
| Source audit (V0) | Readings have an error band or a named gap | Source sections 9.1–9.3 |
| Frame boundary (V2) | No case passed every required point | Faiz figures 9 and 10 |
| Table V frame | Up to 4.97 K low between 2 and 105 min | [Thermal results](../r5-thermal-results.md) |
| Numerical refinement | Mesh and time step errors below 0.05 K | Three meshes and two time steps on the LattePanda |

## Decisions

Keep the corrected readings and show both frame assumptions. The team
recorded the discrepancy without fitting the curve or adding a budget term.
The [comparison plan](../superpowers/plans/2026-11-24-r5e-v2-faiz.md) gives the procedure.

## Open after this step

The early temperature rise remains unresolved. Neither this comparison
nor the short Kiyota pulse establishes continuous rating accuracy.

## Evidence

Main CI passed for [the readings](https://github.com/yusnimawl/srm-forge/actions/runs/45345953827)
and [the comparison](https://github.com/yusnimawl/srm-forge/actions/runs/45744512548).
The original comparison took 56 min 42 s on srmcore 0.8.0.
