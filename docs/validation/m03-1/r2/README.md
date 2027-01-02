# M03B follow-up · Short stacks can change the screening decision

**The mass concern reproduces. No new shortened variant demonstrates 30 kW.** Five shortened children passed the replayed pre-map checks.
Two independent 6/4 parents yielded usable map–field comparisons at 14,851.2 rpm. No base-speed pair passed all checks.
[Registration](PLAN.md) · [Decision intervals](intervals.csv) · [Points](development/points.csv) · [Cumulative receipts](cost.csv)

![Fixed-command comparisons and current boundary](development/comparison.png)

## 2 · The same commands can exceed the density limit under coupling

All eight 295 V base points were computed at 6,630 rpm using one frozen map-selected command each.
Six converged but exceeded 20 A/mm² phase RMS. Dense 720-step waveforms independently show the exceedance.
Two 8/6 points exhausted eight passes without settling. No failed point was replaced or retuned.
Keep these as constraint or numerical diagnostics. None supplies a valid feasible base-speed power label.

| Family | Original decision | Independent parents | Valid at base | Valid at reception |
|---|---|---:|---:|---:|
| 6/4 | Survivor, deferred | 1 | 0 | 1 |
| 6/4 | Iron reject | 2 | 0 | 1 |
| 12/8 | Survivor, deferred | 1 | 0 | 0 |
| 12/8 | Iron reject | 2 | 0 | 0 |
| 8/6 | Survivor, budget cut | 1 | 0 | 0 |
| 8/6 | Iron reject | 1 | 0 | 0 |

[Counts](development/counts.csv) deduplicate by section parent. Both receiving points repeat a base-speed parent.
The historical 600 targeted rows repeat voltage scenarios. This study takes only the 295 V ratio-15 set, with 200 distinct generated IDs.
The old 21 valid development requests, including shared Open slot / Field cut ancestry, do not increase the new independent counts.
No screening error rate, family transfer or promotion policy follows.

## What the shorter variant establishes

6/4 parent 62d854a7e1d0 was rejected for iron at roughly 128 mm. At 115.799 mm the wound child totals 6.9999 kg.
Winding metal contributes 0.538 kg including 0.165 kg of ends. Its 66 turns and two paths are fixed throughout the paired calculation.
At reception the map gives 25.437 kW and the coupled model 25.208 kW. The miss is 4.792 kW before further adverse uncertainty.
At base the same child violates phase RMS density. The parent has no power label. The shorter motor has its own identity.

Unshortened 4a6a912e1a4b delivers 14.584 kW at reception against 14.709 kW from the map. Both received one command at that speed.
Do not transfer these results to the 14,836.36 rpm dog landing. [Fast estimates](development/fast.csv) there and at 300 and 355 V are EM only.
The other shortened cases are 6/4 deep, 8/6 near and 12/8 near and deep. None supports a qualified power claim.
Inputs are targeted. The original Auto search had no assigned winding. The tested fixed winding cannot stand for every allowed option.

## Evidence limits

Of 115 optimistic overlaps, 19 had no compatible grid in the registered 36–80 station range. Five further cases failed rotor stress.
The other 91 passed those preselection checks. Only the named slots were simulated. No claim of physical impossibility follows.
All 120 [random development records](development/diagnostics.csv) lack exact production geometry matches. Their direct sampled-stack labels
stay separate from counterfactual maximum-stack checks. Neither reserved pool has been evaluated.

[Energy](development/energy.csv) compares terminal power after winding drop with closed-loop work and mean field torque. The two usable
points span 28.26 and 12.06 W. Every settled case exceeds the iron-loss fit locally. Shared field debits isolate conversion differences.
[Provenance](development/provenance.json) records the physical design, conductor, mesh, command and raw hashes. This panel uses screening mesh.
Device RMS, actual ripple, hot ten-second capability, recovery and spatial mesh uncertainty remain open.

At 150 km/h, 14.3 high needs 3,792.36 Hz for 16/12 and 5,056.48 Hz for 24/16. The present limit is 2,780 Hz.
[Other ratios](frequency.csv) show the data range needed. Additional steel measurements would also need to cover local flux excursions.
Preserve both families. No changes to production, the signed duty, the 12–15 kW continuous goal or separate 14.724 kW level cruise demand.

## Reproduce on the original runner

Follow the [environment instructions](../README.md) with the original archives, ledger and worktree. The first uncached 6/4 map took 224.65 s.
The pilot finished in 326.778 s. With seven internal workers, map plus point costs reached 936.521 s. Both receiving jobs hit verified maps.
The sequence below records execution. The series verifies completed artifacts before skipping them. The earlier case IDs retain their own paths.
The register and select outputs reproduce the frozen inputs. The second report also includes the chart. No new run is implied.

```bash
nice -n 12 taskset -c 8-15 python -m examples.m03_1.run r2.register 270
nice -n 12 taskset -c 8-15 python -m examples.m03_1.run r2.select 60
nice -n 12 taskset -c 8-15 python -m examples.m03_1.r2.series d0/1200
nice -n 12 taskset -c 8-15 python -m examples.m03_1.r2.series d1/950 d2/1000 d3/1000 d4/1000 d5/950 d6/1100 d7/1000 r0/600 r1/650
nice -n 12 taskset -c 8-15 python -m examples.m03_1.run r2.report 140
python -m examples.m03_1.r2.cost
python -m pytest -q tests/app/test_m03_extension.py
```

## 3 · Field cut resolution

**Field cut keeps its modeled lead in this check.** At 295 V and 14,851.2 rpm the frozen 18.8333–51.8333° command with a 117.98 A cap stays unchanged.
The phase map stays at 33,059.75 W electromagnetic. Only the all-phase field mesh changes first. Then only the station count changes.
[Power and sensitivity](resolution/sensitivity.csv) · [Point identities](resolution/sources.json) · [Independent checks](resolution/work.csv)

| Band divisions | Stations | Increments | Shaft W | Change W | Work spread W |
|---:|---:|---:|---:|---:|---:|
|1,560|52|5|31,459.12|—|18.92|
|3,120|52|10|31,468.70|+9.57|28.38|
|3,120|104|5|31,457.76|−10.94|3.31|

The original 1,560/104 failure remains. Gmsh remeshed adjacent regions. Stator triangles rose from 136,750 to 138,310 and rotor triangles from 71,318 to 72,872.
The first change includes adjacent spatial effects. The two refined grids share those counts and mesh inputs. No global spatial convergence claim follows.
Both new solves settled at full strength in four passes. Terminal reconstruction, current, voltage modes and 360/720-step work checks passed.

The two changes are +2.41% and −2.75% of the 397.525 W two-command gap. Their net is −1.37 W. The refined gap to the existing H command is 396.16 W.
The cut and work ranges stayed apart by at least 280 W. They omit spatial bias, steel excursions, real switching and thermal uncertainty.
Both candidates remain open. Neither the new grid nor the shared loss convention establishes a physical winner.
The accepted M01/M02 results, actual shift dynamics, 170 A peak, provisional 100 A device RMS and strict speed ceiling are unchanged.

### Validation and cost

[Readback](resolution/verification.csv) independently reconstructs cache keys, stack, field torque and saved waveforms. All eight maps were verified.
The first validation looked up maps with the field stack hash. Millimetre round trips change the last binary digit for d6 and d7 by at most 2.78 × 10⁻¹⁷ m.
The corrected check requires the exact initial map representation and the exact converted field representation. Neither case has a usable label.
No solver output changed. The stopped validation and successful retry both count. The [prior holdout](../pools/seal.json) remains sealed.

The 52-station forecast used three times the original 437.53 s. Actual cost was 488.130 s. The next forecast used 2.35 times that cost.
The 104-station job took 803.371 s. This follow-up charged 6,329.331 s, including 6,277.034 field seconds for development and resolution.
Cumulative spend is 11,617.954 of 21,600 s and 10,311.244 of 14,000 field seconds. Unused balances are 9,982.046 and 3,688.756 s respectively.
Keep all task ceilings and the validation reserve. Remaining time does not authorize more requests.

```bash
nice -n 12 taskset -c 8-15 python -m examples.m03_1.r2.series f52/1500 f104/2200
nice -n 12 taskset -c 8-15 python -m examples.m03_1.run r2.validate 210
python -m examples.m03_1.r2.cost
```

## Owner decision

**Keep M03C closed.** The two 6/4 receiving pairs are usable development examples, but the registered base-speed evidence cannot support a missed-design study.
The clearest next decision is whether to register a separate set of current-limited controls on the same eight cached designs to secure valid base-speed pairs.
Keep historical commands and outcomes intact. Require identical control budgets and independent checks. Do not change production screening.
All six M03F checks still need a reviewer PASS before M04. No hardware, deployment or merge.
