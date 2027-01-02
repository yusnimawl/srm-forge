# M03B follow-up · Short stacks can change the screening decision

**The mass concern reproduces. No new variant demonstrates 30 kW.** Five shortened children passed the replayed pre-map checks.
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
