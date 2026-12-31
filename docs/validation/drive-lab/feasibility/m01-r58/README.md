# M01-r58 · The short groups agree before the longer windows do

Mean conversion over pitches 70–72 and 73–75 differed by just 1.56 W at 50 ns.
Two adjacent 18-pitch groups still differ by 159 W of conversion. Their conditional adjusted shaft estimates differ by 158 W.
The latest estimate is **31.975 kW adjusted**, 4.57 kW/kg active. The material fit limitation remains.
[Loss ledger](ledger.csv) · [Pitches](pitches.csv) · [Regional estimates](iron.csv) · [Manifest](manifest.json)

![Near-steady conversion, linkage and peak current](trend.png)

Dashed lines show the shaft minimum before deductions, ideal mean turn-on linkage and clamp setting.
The last three pitches averaged 32.304 kW conversion. Turn-on linkage reached 15.82 mWb·turn.
The highest switch peak was 114.98 A and highest single-pitch switch RMS was 63.53 A. The 125.29 A trip remains inactive.

## Independent occupied-state checks

[107 frozen predictions](envelope-freeze.json) cover both grids across spinning startup, buildup and approach to steady operation.
Select actual phase peaks in excitation and return, minimum pivots, torque extremes, maximum stored energy, fastest rise in peak current and largest local displacement.
[All checks passed](extrema.csv) against fresh nonlinear solutions. The worst linkage difference was 0.0448 mWb·turn or less, torque equivalent below 200 W.
[2,197 displaced probes](checks.csv) also passed. These comparisons use the same spatial mesh. They do not bound material or spatial discretization error.

## Convergence test registered before the next blocks

Starting 75 pitches after 2.425 ms, measure 75–111 and 111–147 at exact fractional endpoints.
Each window spans six full revolutions and 20 carrier bins. Keep rolling clock and currents. Compare both grids, flux work and torque.
Require peak drift ≤1 A, RMS drift ≤0.5 A, power differences ≤50 W, timing ≤100 ns and closure ≤5 W.
Keep 1.27 A local validity and all field checks. Repeat the [carrier comparison](offsets.csv) through the last measured interval.

## Cost and reconstruction

[First](first-receipt.json) and [second](receipt.json) trajectories, [fresh extrema](audit-receipt.json) and [loss sampling](loss-receipt.json) bring M01 to 63,290.78 s.
Use the retained private archive with `python -m examples.converter.r57_report 58 batch-03 39 --loss loss-05`.
The monitored modules were `r57.run`, `r58_envelope` and `r57_loss` under `examples.converter`.
No control changes, hardware activation or M02. The next two windows use three guarded batches of up to 24 pitches each.
