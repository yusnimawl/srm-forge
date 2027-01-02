# 2 January 2027 · M03B follow-up registration

The owner accepted [M03A as an audit and M03B as partial](https://github.com/yusnimawl/srm-forge/tree/b1e1b7bdc42a26194123d75b474d1b248510395e/docs/validation/m03-1).
Test maximum-stack exclusions and the sensitivity of Field cut. Retain the [duty](../duty.json), [original registration](../pairs/PLAN.md),
[original command panel](../pairs/points.csv) and [audit seal](../pools/seal.json). No change to production. Stop before M03C.

## 1 · Reproduction before new outcomes

The [check](check.json) covers 200 historical 295 V records at 6,630 rpm. The stack target takes the larger of the 1.05 material margin and
1 + 0.10 torque floor, then multiplies by 1 + 0.12 rated allowance. No override applied. This gives 1.232 × 43.20949 = 53.23409 N·m.
All 33 nontrivial lower stacks agree to 1e−8 relative. Production compares iron at the generator's longest admissible stack first.
Among 131 first mass rejections, 26 in 6/4, 40 in 8/6 and 49 in 12/8 have iron and optimistic torque overlap. Viability is unresolved.

[Intervals](intervals.csv) use the Auto maximum MMF rectangle at fixed section. Lower length equals top length times target over top bound.
The upper endpoint uses 6.9999 kg and subtracts the fixed end-turn mass before scaling both iron and straight conductors.
An inverted interval is empty. The endpoint is a candidate, subject to fixed winding, self-start, physical length, speed and strength.
Record exclusions and the original terminal reason. A variant can pass a different decision without repairing the original motor.

## 2 · Frozen targeted sample

[Requests](requests.json) pin physical designs, windings, material and lineage in execution order. The source is only the 295 V M03A population.
Preserve each original generated ID and exact geometry. A survivor keeps its stack. A rejected parent gets a shorter child only.
All fixed-winding experiments have new IDs. An original Auto search has no final winding at this stage. Keep all 600 targeted rows separate
from the 120 random development diagnostics. Reconcile the latter against actual generated geometry hashes before any label comparison.

| Slot | Family | Original ID | Original decision | Stack mm | Turns / paths | Stations |
|---:|---|---|---|---:|---:|---:|
|0|6/4|4a6a912e1a4b|deferred|133.051|47 / 2|42|
|1|6/4|62d854a7e1d0|near mass|115.799|66 / 2|57|
|2|12/8|d85ec4b3f3db|deferred|135.720|63 / 4|60|
|3|12/8|00dad0f2705f|deep mass|87.391|66 / 4|42|
|4|8/6|f009817e7f28|budget cut|121.907|58 / 2|56|
|5|6/4|a9837909ed9d|deep mass|87.729|66 / 2|54|
|6|8/6|68d44fc7d26e|near mass|92.704|59 / 2|76|
|7|12/8|391c478aad1d|near mass|130.878|40 / 4|66|

Near means at most 5% above the iron gate. Deep exceeds 20%. Within each stratum sort by descending fixed 170 A optimistic bound.
Break ties with the SHA-256 of seed 20270102 and ID. Inclusion is deterministic, one for listed primaries and zero otherwise.
Only if a primary has no supported input or valid mesh/map before opening a paired result may its listed second choice enter.
Never replace an unfavorable or nonconvergent outcome. No probability inference. Original development and reserved allocations stand.

Fix turns/path nearest 29.5 × phases/4 × 6/rotor poles, favoring more paths on ties, within the existing wire-density screen.
This scales an H-based turns assumption for exploration. No Auto reselection or independent turn optimization.
Use the native screening mesh, 40-angle and 8-current request plus low-current sample, 20 reference turns up to the fixed winding's 170 A equivalent.
Validate provenance, design, excitation, range, complete grid, absence of filled cells, current cap and independent cache readback.

### Common commands

Test each supported primary at 295 V and 6,630 rpm first. If affordable add 14,851.2 rpm for slots 0 and 1, in order.
Keep 14,836.36 rpm dog, 300 and 355 V checks separate as fast-only context for these designs. No transferred switched labels.
Use the capability 360 × 80 search, 1/.95/.90/.80 fractions of the ripple-limited cap. Use the first admitted command only.
Freeze on, off and cap for the field solver. No retuning. Keep phase current, controls and losses linked to each operating point.

Use 120 °C winding, 420 V ripple screen at 20 kHz, 170 A device peak, 20 A/mm² phase RMS. Device RMS and hot duty open.
Check self-start, actual active mass, hard limits at 19,890 rpm and phase-aligned uniform stations before FE. Use seven inner workers.
Eight coupling passes maximum, full strength, change below 0.005 and residual below 0.01. Require periodic 360/720 valid modes,
no map overrun, valid sampled and dense currents, terminal/work agreement within 1e−5 W plus 1e−9 relative tolerance.

Compare signed field minus map shaft W using identical iron and drag debits. Report phase and ripple-inclusive peaks and cut sensitivity.
Over 50 W spread or straddling 30 kW stays unresolved. A point above 30 kW is conditional. Flag every steel-fit excursion.
A stage decision change requires the actual shorter child to pass stage one and mechanical checks. No longer-parent label or recall estimate.
Report distinct usable parents by family and historical decision. [Material coverage](frequency.csv) is a model-support question.

## 3 · Field cut resolution

At 295 V, 14,851.2 rpm keep the exact archived rank-zero Field cut command, original phase map, stack and winding.
Preserve the failed 1,560/104 grid. Compare archived 1,560/52 to 3,120/52 first, then 3,120/104 to 3,120/52.
Pin the solver design and cache separately by band, count, motor, command and duty. At 3,120 divisions both grids align with four phases
and use 10 and 5 increments per station. Verify mesh quality and every snapped angle. Gmsh can change adjacent triangles.

Stop on unsupported mesh, failed numerical checks or inadequate reserve. No rounding or substitution.
Report signed changes, work and cut intervals relative to the 397.525 W two-choice H/F separation. Do not infer physical ordering.
A change of sign, overlap or unresolved numerical sensitivity preserves both candidates.

## Budget

Use the original ledger, including every failure. Start 5,288.623 / 21,600 s and 4,034.210 / 14,000 field seconds.
Allow at most 6,200 new field seconds for development including maps and validation inside field jobs. Reserve 3,765.790 for Field cut.
Start with a 1,200 s guarded map-plus-point pilot. Reforecast from measured cost. Bound later reservations by 2,200 s per field task.
Plan 1,500 s and 2,200 s maxima for the two Field cut jobs. Retain 3,000 s validation reserve and 8,500 s batch cap.

No new field work if a full reservation cannot fit. Stop a line on a guard failure, diagnose and resume only from verified evidence.
Keep the original worker locks, service queue checks, swap, temperature and free disk floor. Preserve prior manifests, raw files and receipts.
No calibration or blind labels, policy changes, M03C–F execution, hardware activity, merge or deployment.
