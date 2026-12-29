# M01-r57 · Conditional shaft estimate reaches 31.45 kW

The 50 ns estimate over the latest six pitches is **31.447 kW adjusted**, or 4.49 kW/kg active.
This exceeds the 30 kW minimum by 1.447 kW under the stated loss assumptions. The preceding six pitches gave 31.140 kW.
The 307 W change exceeds the 50 W settling tolerance and the iron model exceeds its fit range. **No shaft pass yet.**
[Loss ledger](ledger.csv) · [Pitches](pitches.csv) · [Regional losses](iron.csv) · [Manifest](manifest.json)

![Power, linkage and switch peak against pitch](trend.png)

The dashed lines mark the 30 kW target before deductions, ideal mean turn-on linkage and 125.29 A trip.
Pitch numbers continue from [r56](../m01-r56/README.md). Last three-pitch conversion reached 31.813 kW, up 129 W.
Peak current reached 112.24 A, still below the clamp. Increasing the threshold would leave the observed gates unchanged.

## Same-interval shaft accounting

| Final six pitches, 50 ns | W |
| --- | ---: |
| Torque conversion, after bridge and winding DC losses | 31,748.40 |
| Estimated regional iron | −206.13 |
| Bearing and windage | −27.14 |
| Additional high laser-cut allowance | −67.85 |
| Conditional adjusted shaft | **31,447.27** |

The 100 ns estimate gave 31,428.96 W using the same placement fields.
Changing field resampling from 64 to 128 per pitch changed the 50 ns estimate by 3.68 W.
Neither variation bounds the material fit error. Switching heat, AC winding effects, pack and thermal limits remain open.
The 20 A/mm² screen, 170 A peak and 100 A provisional RMS do not establish a 10 s rating.

## Evidence and cost

[1,014 direct comparisons](checks.csv) passed. Worst torque error equivalent stayed below 210 W and displacement below 0.715 A.
[All four carrier origins](offsets.csv) still agree. [Groups](windows.json) and [blocks](blocks.csv) retain full-grid timing and energy checks.
Use the [r50 loss method](../m01-r50/README.md) on 256 equal-area samples per region. [845 fields](coverage.json) were within 0.015 A of their nearest 50 ns states.
[Trajectory](receipt.json) and [loss sampling](loss-receipt.json) used 5,470.65 and 22.77 s. Total M01 cost is 50,755.52 of 180,000 s.

## Reproduction and next check

Executed under the owner-approved monitor with 8–15 affinity using `python -m examples.converter.r57.run`, then `python -m examples.converter.r57_loss`.
Rebuild from the retained archive with `python -m examples.converter.r57_report 57 batch-00 21 --loss loss-01`.
Continue until adjacent groups warrant longer settling windows. Check the occupied field envelope and independent refinement before any acceptance claim.
M02 and active hardware work remain excluded.
