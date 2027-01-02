# M03B registration · 1 January 2027 Jakarta

Freeze this document, [sampling constants](../../../../examples/m03_1/registration.py), [prior](prior.json), [duty](../duty.json) and [layouts](../drive/layouts.json) before new labels.
The question is whether an independent-phase map and a coupled all-phase field model agree at a common command.
All old outcomes and deliberate stress cases are development only. No change to the production funnel.

## Population before filtering

Use 96 independent eight-coordinate uniform draws per family in generator._machine order at ratio 15 with the 295 V audit inputs.
Use 80–200 mm OD, variable stack capped at 180 mm, aluminium, alternating, 0.10 mm JFE, 20 map turns.
No eligibility filter or replacement. Preserve invalid, unsupported and precluded cases. Keep self-start mandatory.
Families 6/4, 8/6, 12/8, 16/12 and 24/16 have equal weight. This is a design-space prior, not fleet prevalence.

Spawn five NumPy SeedSequence(20270101) children in that order. Per child use default_rng, draw (96,8), then permute indices.
First 24 development, next 12 calibration, last 60 independent audit. Conditional inclusion 1/4, 1/8 and 5/8.
Group by section excluding stack coordinate. Preserve all variants together. Stop on duplicate section. No calibration tuning.
Publish raw design coordinates and digests, no final labels or scores. Do not evaluate audit draws. Verify the seal before reuse.

Use all development draws for diagnostic stage margins. Report calibration membership only. No family transfer claim.
Include every M03A ID with probability one in a separate targeted set. Record survivors, prior family exclusions and near/deep misses.
Near means within 5% at the failed bound. Deep exceeds 20%. Keep intermediate failures. No selection credit across frames.
Include the mass boundary at 6.9999 kg and archive overmass controls, limited-current variants and iron-fit flags.

## Paired quota and scoring

Use the 14 rows of [coupled.csv](../../drive-lab/feasibility/coupled.csv) including invalid points. Profile only known archive controls.
Add exactly the ten registered requests if supported. Inclusion one for named cases and zero for other FE requests.
H, Field cut F, Open slot O and E are fixed development designs. O/F share parent. No blind or calibration FE labels here.
This convenience panel cannot estimate population rates. Mark unsolved cells partial, including families without validated maps.

Pair identical 120 °C winding, bus, speed, ideal phase limiter and command using the registered maps and full-strength original coupling.
Subtract the same coupled iron and mechanical estimates from each EM result to isolate coupling. Keep DC copper in the input ledger.
This shared debit cannot test fast iron prediction. Carry extrapolation and unmeasured inverter, thermal and dynamic limits.
Compare H/F at 295 V and 14,851.2 rpm first at archive rank zero, then independently maximize each model over ranks zero and one.
Use the same 360 × 80 screen, fractions 1/.95/.9/.8 and two admitted controls each. Require valid pairs for both. Never replace a failure.

Preserve archived convergence, current, voltage-mode, support and periodicity checks. Compare field power with 360/720 loop work.
Show sampled and dense phase extrema and separate ripple allowance. Preserve missing device RMS and physical margins explicitly.
Compare 52/104 field stations at fixed command separately from angular integration and mesh refinement.
Envelope the estimates and available adverse cut sensitivity. Report signs as uncertain if envelopes overlap or systematic gaps remain.

High performance requires supported minimum hot ten-second shaft above 30 kW at 295 V with every duty limit satisfied.
Track conditional point margins separately. Maximize shaft/30 kW, specific power/(30/7 kW/kg), 50 km/h pull/1 kN and 10 s speed/150 km/h.
Minimize active kg/7, complete kg/30, acceleration time/10 s and losses/30 kW. Compare ripple and losses only at equal output.
No weighted score, clipping, imputation, population inference or optimizer trial. Preserve separate 300 and 355 V sensitivity.

## Cost and stops

12 historical 52-station runs took 266–520 s each, median 385 s. Setup took 5.77 s. Two archived seed replays took 0.42 s.
Allow eight ordinary points and two doubled points at 2 × 520 s per 52 stations, rounded up for 62 stations and startup.
Forecast about 4,700 s central. Limit new field batches including retries to 14,000 s cumulative and individual jobs to 2,200 s.
Keep at least 3,000 s for validation. At registration 1,142.63 of 21,600 s charged. All study tasks use guarded receipts.

Run in order, reusing verified matching checkpoints. Skip further solves if a full next reservation cannot fit.
Pause on service or resource events. Diagnose failures before retry. Quarantine identity or validation failures. Never promote extrapolation.
Attempt the known 90-choice Drive Lab regression only on matching caches. Stop after publishing coverage and seal, before M03C.
