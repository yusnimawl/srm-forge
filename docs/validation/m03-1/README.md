# Rev B M03.1 · Drivetrain and screening evidence

**Owner accepted M02 at [f99b908](https://github.com/yusnimawl/srm-forge/pull/80) on 1 January 2027 as a conditional numerical result.**
M01 and M02 remain separate anchors. Physical qualification, hot boost, recovery, continuous operation and actual shifts remain open.
[Verified reference manifests](references.json) · [Study contract](duty.json) · [Source](../../../examples/m03_1/) · [Receipts](cost.csv)

**2 January · Awaiting owner review.** [M03A](audit/families.csv) reconciles all 600 records.
[M03B](pairs/retune.csv) finds 21 valid pairs across two families. Field cut leads H by 398 W at equal command budgets.
Coverage is partial. Keep the other families open and preserve the [sealed audit](pools/seal.json). No production policy changed.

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

### The map picks H. The coupled model picks Field cut

At 295 V and 14,851.2 rpm the map gives H a 936 W lead. The coupled field gives Field cut a 457 W lead.
Giving each design two commands reduces the coupled difference to 398 W. The best tested command changes for H only.
Keep both designs. Neither a 398 W lead nor the conditional 30 kW crossing establishes a physical winner.
[Registration commit](https://github.com/yusnimawl/srm-forge/commit/6affbc67bdb126ef8d914261ea21d89705bf6973) · [Commands and results](pairs/points.csv) · [Equal quotas](pairs/retune.csv)

![Shaft power under matched commands and equal retuning quotas](pairs/shift.png)

| Point | Design | Map kW | Coupled kW | Low sensitivity kW |
|---|---|---:|---:|---:|
| 295 V nominal | H | 33.784 | 31.002 | 30.937 |
| 295 V nominal | Field cut | 32.848 | 31.459 | 31.368 |
| 295 V nominal | Open slot | 32.477 | 31.352 | 31.283 |
| 295 V nominal | E, 12/8 | 27.158 | 28.091 | 28.014 |
| 295 V dog | H | 33.766 | 30.984 | 30.920 |
| 295 V dog | Field cut | 32.825 | 31.437 | 31.347 |
| 300 V nominal | H | 34.036 | 31.239 | 31.171 |
| 300 V nominal | Field cut | 33.036 | 31.589 | 31.510 |
| 355 V nominal | H | 36.070 | 33.359 | 33.288 |
| 355 V nominal | Field cut | 34.446 | 32.938 | 32.849 |

The table uses rank zero. Dog means a fresh steady solve at 14,836.363636 rpm after the nominal coast.
It gives H about 18 W less than at nominal reception. No traction or shift transient was solved.
At 355 V H leads by 421 W in the coupled model. The decisive 295 V result still favors Field cut.
Each row uses its own current history. No cross-design loss or torque ripple comparison is implied.

### What changed under coupling

The fast estimate uses a periodic independent-phase stroke. The coupled estimate settles all phases and averages field torque.
Both subtract the same field iron and mechanical losses within a pair. This isolates conversion error but cannot validate standalone loss predictions.
Winding DC loss enters modeled input once. The sensitivity column takes the lowest of three power estimates with adverse cutting.
Every solved point leaves the iron-loss fit locally. Those sensitivities do not bound systematic error.

### Compare only like quantities with the accepted references

At 18,961.8 rpm the [archived limiter](../drive-lab/feasibility/high-speed-phase/README.md) uses 17.5–48.167° and 125.29 A. With adverse cutting it gives 34.858 kW.
[Switched M01](../drive-lab/feasibility/m01-r63/README.md) uses compensated 17.300–48.100° and 150 A protection. It reaches 36.243 kW.
At 14,851.2 rpm the H limiter uses 18.333–50.667° and 125.29 A. [Switched M02](../drive-lab/feasibility/m02/README.md) inserts encoder-timed freewheeling.
M02 reaches 31.250 kW after cutting and drag. Neither difference isolates switching alone. Field cut has no equivalent switched anchor.

### M03B coverage is partial

[Coverage](pairs/coverage.csv) counts 14 archive and ten new requests. Twenty-one meet the numerical pairing checks, including nine new pairs.
Of those 21, 15 exceed 30 kW conditionally and six miss. Twenty are 8/6 and one is 12/8. Open slot and Field cut share ancestry.
There are no registered 6/4, 16/12 or 24/16 coupled labels. The fresh random draws have screening diagnostics only.
The [90-choice regression](pairs/grid.csv) matched all archived mass and power values within tolerance. Maximum power discrepancy was 0 W.

Two full-command H cases at 884 and 1,768 rpm failed dense voltage-mode checks. The latter spans 89 W.
The lower-current 1,768 rpm case changes command and angular sampling together. Keep it separate from refinement.
Field cut has 1,560 band divisions, or 260 per pitch. Uniform 52 stations take five increments each. A 104 grid needs 2.5.
The solver stopped before FE. The new preflight records the rejection. No rounding, replacement command or mesh change.

### Numerical checks

[Terminal work](pairs/work.csv) reconstructs conversion from phase voltage less winding drop and midpoint current over one pitch.
Compare against closed current–flux work, with endpoint residual separate, and mean field torque times speed.
Every retained point spans at most 24.78 W across field and 360/720-step estimates. A spread above 50 W stays unresolved.
[52 → 104 stations](pairs/resolution.csv) changes H by −15.69 W at nominal reception and −8.04 W at 14,000 rpm.

At 14,000 rpm H loses its conditional margin under adverse cutting. Keep it unresolved for selection.
Full-mesh angular checks cannot bound spatial discretization error. No independent mesh pair exists here.
The [validation reference](../../validation-report.md) has 15% aligned inductance and peak linkage gaps and 19.2% peak torque error against a 10–15% target.
These external gaps are warnings, not error bars for this motor.

### Current and duty

The 295 V nominal H / Field cut commands reach 125.29 / 117.98 A phase peak. Phase RMS maxima are 85.17 / 78.59 A over the sampled or dense pitch.
With analytical ripple, the estimated device peaks are 169.936 / 165.550 A. The H estimate has about 0.064 A spare.
E reaches 19.09 A/mm² near the 20 screen. No new case measures ripple or resolves 100 A device RMS over the boost.
Retain the 170 A peak, 7 kg active mass and strict 20,000 rpm limits. M02's 0.321 A startup trip margin is a separate switched result.

The 4,096-count M02 schedule needs about 1.014 million edges/s. Keep the emulator limit at 400,000.
Carry steel fit, cutting, mesh, sensing and gate delay, SiC losses, AC winding losses, current sharing, pack, thermal and manufacturing uncertainty.
Ten seconds hot, repeat recovery and continuous cooling remain unverified. The gearbox inertia, braking capacity and timing could reverse the choice.
No motor or transmission qualifies for release.

### Reproduction and cost

Use the dedicated worktree, original pinned archives and the environment above. The [registered motor hashes](pairs/prior.json) bind [motors](pairs/motors.json).
[Scenario and raw evidence digests](pairs/sources.json) link to each cache key. Old local cases live under the capability worktree's runs/map1.
The service checkout supplies original case, Drive Lab and map caches. Missing archives cannot be reconstructed from the PR alone.
For a portable evidence check run the pytest command below. The remaining commands document the authorized study sequence.

```bash
python -m pytest -q tests/app/test_m03*.py tests/test_import_rules.py tests/app/test_app_layering.py tests/maps/test_engine_revision.py
python tools/engine_digest.py
nice -n 12 taskset -c 8-15 python -m examples.m03_1.run profile 150
nice -n 12 taskset -c 8-15 python -m examples.m03_1.run sample 320
nice -n 12 taskset -c 8-15 python -m examples.m03_1.campaign 10
nice -n 12 taskset -c 8-15 python -m examples.m03_1.run reduce 580
python -m examples.m03_1.receipts
```

The campaign resumes at the first missing registered case after verifying prior receipts. One request uses up to seven internal FE workers on CPUs 8–15.
The occupied ledger and run locks stay local. Each numbered batch retains its own output. Compare reduction files to pairs/ excluding timings.
The transport outputs use batch 005, which supersedes 003. Sample manifests go in pools/. Retain the original registration and all failed receipts. No further runs are scheduled.
[Study spend](cost.csv) is 5,288.623 s including failures, 16,311.377 s unused. Software tests, writing and CI are separate.

### Owner decision

Keep fixed 14.3 as the benchmark and 18 → 14.3 as the leading two-speed comparison. Retain 18 → 14 for overspeed sensitivity.
Keep planetary and dog options open. Carry H and Field cut together. Check Field cut on a compatible angular and spatial refinement before selection.
For the next review, prioritize independent 6/4 and 12/8 coverage and a justified loss model for the two excluded families.
M03C has not started. All six M03F checks and an independent reviewer PASS remain mandatory before M04.
