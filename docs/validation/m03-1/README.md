# Rev B M03.1 · Drivetrain and screening evidence

**Owner accepted M02 at [f99b908](https://github.com/yusnimawl/srm-forge/pull/80) on 1 January 2027 as a conditional numerical result.**
M01 and M02 remain separate anchors. Physical qualification, hot boost, recovery, continuous operation and actual shifts remain open.
[Verified reference manifests](references.json) · [Study contract](duty.json) · [Source](../../../examples/m03_1/) · [Receipts](cost.csv)

## 1 · The same candidate ID contained different windings

[Fixed replay](identity.json) of December 8/6 case 22cb25162f06, 300 V, one path, copper. The final geometry and materials match.
The saved winner carries a 30 s legacy requirement. Keep that separate from the 10 s duty and the H-7.0 aluminium motor.
Values below are current-code electromagnetic envelope estimates from the three saved 20-turn maps. They exclude shaft debits.

| Source | Turns | Limit A | Hot Ω | 6,630 rpm kW | 19,890 rpm kW |
|---|---:|---:|---:|---:|---:|
| Search | 47 | 116.204 | 0.11987 | 33.007 | 37.915 |
| Rated | 46 | 118.731 | 0.11483 | 33.428 | 38.713 |
| Coupling setup | 60 | 155.720 | 0.19536 | 31.662 | 33.117 |

[Finalist import](https://github.com/yusnimawl/srm-forge/blob/62bbcfa/src/srmapp/bike_search.py#L304-L306) first drops fixed identity.
Rating reruns Auto. Export calls that same helper and writes 46 turns in geometry with no fixed winding.
The logs lack the intermediate ranking needed to separate final-stack map effects from thermal reselection.
Search used a 141.456 mm reference rescaled to 96.365 mm. Rating used the final length directly.

[Device peak change](https://github.com/yusnimawl/srm-forge/commit/805e001) widened the later map from 273.08 to 1,092.25 A at reference turns.
Both earlier limits reproduce 20 A/mm² and 5,461.61 A-turns. The later limit reproduces ripple clipping at 916/1,000 of 170 A.
[Coupling](https://github.com/yusnimawl/srm-forge/blob/bae1285/examples/coupling_check.py#L110-L130) followed Auto selection. It cannot explain a difference between these windings.
The original app versions are recorded. Exact launch binaries, historical polarity and full thermal rankings remain unverified.

## Replay boundary

The study wrapper preserves the resolved current separately from FixedWinding, rejects Auto and pins the original map.
Two unrestricted current-version scans stopped on system swap activity. Their outputs are excluded. No ranking, thermal or physical equivalence is claimed.
Use the checkout environment with BASE pointing to the service checkout and CPU affinity 8–15. Run from the isolated worktree.
Keep the local ledger and archives intact. Tests use published fixtures. New study commands require remaining authorization.

```bash
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 PYTHONPATH="$PWD:$PWD/src"
nice -n 12 taskset -c 8-15 python -m examples.m03_1.run identity 220
python -m pytest -q tests/app/test_m03_package.py
```

## 2 · Low gear improves pull. Synchronization and grip can erase the gain

All [42 archived scenarios](drive/replay.csv) reproduced including missing outputs. [Residuals and half-step checks](drive/legacy.json).
The table uses the seven-point H coupled curve at 295 V, nominal cutting, level road, 93% driveline and 250 ms coast.
These are interpolated estimates with full available torque. Neither switched anchor enters the curves. No hot-start power claim follows.

| Overall reduction | N at 50 | 50–90 s | 80–120 s | km/h after 10 s | rpm spare at 150 |
|---|---:|---:|---:|---:|---:|
| Fixed 14.3 | 1,013 | 4.030 | 5.353 | 128.74 | 1,038 |
| Fixed 15 | 1,063 | 3.829 | 5.110 | 130.98 | 110 |
| 18 → 14.3 | 1,277 | 3.202 | 4.890 | 133.38 | 1,038 |
| 18 → 14 | 1,277 | 3.202 | 4.919 | 132.99 | 1,436 |
| 20 → 15 | 1,421 | 2.933 | 4.750 | 135.40 | 110 |
| 18 → 14.285714 dog | 1,277 | 3.202 | 4.890 | 133.37 | 1,057 |
| 22 → 18 → 14.3 | 1,537 | 2.730 | 5.076 | 134.07 | 1,038 |

![Force and shaft speed against road speed](drive/drives.png)

[Cases](drive/cases.csv) vary wheel rpm ±1% and interruption from 100 to 500 ms. The 300 and 355 V comparisons use separate fast curves.
Fixed 15 and 20 → 15 reach 20,088.9 rpm with +1% wheel rpm. The 20 low also has only 198 rpm nominal pre-shift reserve.
The three-speed example shifts at 92 and 118.68 km/h. It gains 0.69 km/h at 10 s over 18 → 14.3 while adding a shift.
Blank travel values lack coverage or acceleration. Times beyond 10 s extrapolate boost. [Layouts](drive/layouts.json)

### Wheel demand and interruption

[20 km/h and 10% grade](drive/pull.csv) use the fast curve where the coupled samples run out.
The 18 low predicts 1,426 N at 20 km/h, leaving 1,079 N on the grade before traction limits.
At 120 km/h the wheel requires 13.69 kW on the level, or 14.724 kW shaft at 93%. A 12 kW continuous motor alone falls short.
The cruise energy balance says nothing about sustainable motor temperature.

[Landings](drive/landings.csv) use road-load coastdown. At 118.6800 km/h, 18,884.37 rpm falls to 117.4825 km/h road speed.
The nominal receiver is 14,851.2 rpm. The dog gears land at 14,836.36 rpm. Do not transfer M02 to this lower point.
[Pull across shifts](drive/gaps.csv) falls from 985 N to 883 N on the dog example, with zero applied pull during interruption.
Tyre growth of 1.5% lowers wheel rpm by a factor of 1/1.015. Evaluate +2% overshoot separately. No measured transient envelope exists.

Removing kinetic energy uses half the motor-side inertia times the difference of squared angular speeds.
Per 0.001 kg·m² the nominal change requires 746 J and 1.69 N·m over 250 ms. Torque scales inversely with synchronization time.
For the dog at 0.003 kg·m², reserving 120 ms for actuation leaves 130 ms, requiring 9.78 N·m and 17.27 kW average absorption.
Zero or negative time fails. A 10 kW sink falls short. Neither available braking torque nor pack acceptance has been demonstrated.

### Packaging remains open

[Tooth arithmetic](drive/teeth.csv) assumes common standard module 1–1.5 mm. The 20:84 and 24:80 pairs both span 52 modules.
A 14:60 final drive gives overall 18 and 14.285714. At 30 kW near shift the smaller pinion sees about 1.0–1.52 kN tangential.
A 12.7 mm chain pitch gives up to 2.25 kN tension difference there. Check sprocket wear, center distances and bearing loads.

[Planet assembly](drive/assembly.json) has 37 + 2 × 53 = 143 teeth. Sun held, ring driving gives 180/143. Locked gives unity.
Both need 20:66 shared gears and a 15:65 chain to produce 14.3 downstream. Three or four equally spaced planets fit the tip check.
Five and six satisfy phasing but clash at standard addendum. The ring pitch diameter alone is 143–214.5 mm, before rim and case.
Ring absolute speed reaches 141–212 m/s near shift. Relative mesh speed is lower. The table's ring load is total, before planet sharing.

### Mass and loss sensitivity

[Component ranges](drive/hardware.csv) are illustrative priors. Add 2.5–6 kg to active mass for motor hardware.
Motor plus mechanical drive spans 13.75–22.40 kg fixed, 15.30–26.40 dog, 16.35–29.35 planetary and 16.65–29.80 three-speed.
Include gears, shafts, bearings, selector, actuator, housing, lubricant and final drive. Exclude battery and electronics.
The overlap leaves the lightest architecture unresolved. No layout has demonstrated strength, lubrication or service life.

[Combined sensitivities](drive/sensitivity.csv) replace the 18 kg motor and drive allowance within 300 kg and replace the 93% total.
Use 99–96.5% common mesh, 98.5–95.5% chain and 99–97.5% parasitic factors, plus 98–95% for the moving planetary set.
Reflect motor inertia to the tyre, add 0–30 kg wheel-equivalent inertia and cap pull at friction × driven load.
The pessimistic dog reaches about 117 km/h in 10 s, comparable with fixed 14.3. These joint extremes are scenarios, not percentiles.

[One change at a time](drive/break_even.csv), the coupled 50–90 advantage disappears at about 74 kg added mass or 76.73% efficiency.
Grip, inertia and shift timing can matter much earlier. Retain fixed 14.3, 18 → 14.3 and 18 → 14 for evaluation.
Keep other layouts in the evidence. Measure inertia, torque interruption, tyre loading and regeneration before choosing.

Run the guarded module with task `transport 120`. The extension reuses Road from gears.py. It fixes the shifts instead of
reoptimizing handover.py's integer-ratio screening objective. It integrates powered legs in 0.05 km/h steps and preserves missing data.

## 3 · M03A reconciles the search. It cannot rule out whole families

At 19,890 rpm the 16/12 and 24/16 families exceed the steel loss fit by 1,198 and 2,524 Hz.
The 12/8 family has only 128 Hz headroom. Changing ratio can change admission even at identical vehicle speed.
These are coverage limits. None of the screens proves physical impossibility across allowed stacks, windings and gears.
Retain the original safety decisions and flag unsupported designs for independent review.

| V | Attempts | Generated | Screen reject | Stress unsupported | Budget cut | Map deferred |
|---|---:|---:|---:|---:|---:|---:|
|295|259|200|165|0|23|12|
|300|259|200|42|3|143|12|
|355|259|200|165|0|23|12|

[Inputs](audit/audit.json) hold the ratio-15 jacket search at seed 0. Only 300 V reproduces the legacy specification.
295 and 355 V use aluminium, alternating poles and a 7 kg cap. Differences across these cases cannot isolate voltage.
[Families](audit/families.csv) → [draws](audit/draws.csv) → [signed margins](audit/rules.csv) → [terminal IDs](audit/outcomes.csv).
Join on bus, ID and parent. Positive margins favor admission. Blanks mean no threshold, missing value or stage never reached.

The original stage checks iron alone at the **longest** candidate stack before stack solving. A shorter stack can weigh less.
The saturation input feeds an optimistic rectangle. Its torque is neither adjusted shaft torque nor evidence of actual saturation.
The ledger includes diagnostic margins after the first failing rule. The reason column preserves production precedence.
The reported winding count uses density mode up to 500 turns. See [December map identities](identity.json) for actual fixed replays.

### What reached evaluation

Two deterministic prior fixtures reproduce the production map order independently. None feasible consumes 12 slots per run.
All feasible caps each family at three. The first fixture supplies terminal IDs. An empty-cache probe returns map_missing for all 36.
[Archived evaluations](audit/shortlist.csv) reproduce all ten rank positions from 72 December records, with 55 infeasible and seven rank cuts.
Historical records lack pre-map logs. The current replay cannot recover their exact rejected draws or numerical failure frequency.

The legacy torque and loss-only ranks use Auto windings and electromagnetic envelopes. They cannot validate H's switched commands.
M01 and M02 include distinct commutation and converter debits. Keep their steady 36.243 and 31.250 kW values separate.
Run task `audit 400` via the same guarded runner. Source at f99b908 is unchanged. The engine digest needs no refresh.
Isolated swap reads suspend the group until eight seconds quiet. Sustained reads or writes stop the batch.

[Costs](cost.csv) include failed attempts. A monitor counter changed the in-memory reservation in batch 008.
The ledger caught the mismatch. Recovery charged the full 360 s. Counters now enter receipts only after the comparison.

## 4 · M03B

[Preregistered sample, scoring and stop rules](pairs/PLAN.md) · [Development cost profile](pairs/prior.json)

### M03F holdout

[Sealed audit](pools/audit.csv) · [Integrity digest](pools/seal.json) · [Calibration](pools/calibration.csv) · [Development](pools/development.csv)
All 480 section IDs are unique. Each family contributes 24 development, 12 calibration and 60 blind audit draws.
Only design coordinates are public for the two reserved pools. No outcomes have been evaluated there.
The holdout represents the registered design prior, including invalid draws. Effective numbers after eligibility are unknown.

[Development diagnostics](pools/diagnostics.csv) preserve every original draw. [Targeted cases](pools/targeted.csv) include all 600 M03A entries.
Among the targeted records 17 are near misses, 59 intermediate and 296 deep. Repeated buses share section parents.
These are deliberately different frames. Neither is a new field label. Do not infer error rates or family transfer.
Run guarded task `sample 320`. Check the audit file SHA-256 against the seal before reuse.
