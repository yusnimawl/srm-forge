# M02 · Receiving point clears 30 kW in the switched model

**31.250 kW adjusted shaft, 20.094 N·m and 4.46 kW/kg active** at 14,851.2 rpm and 295 V loaded.
The lowest estimate clears the minimum by **1.246 kW**. Numerical convergence passed. Physical acceptance remains open.
[Decision](decision.json) · [Power ledger](ledger.csv) · [Waveforms](pitch.csv) · [Cost](cost.csv) · [Manifest](manifest.json)

## What the result supports

Keep the 18 → 14.3 option available for comparison. The [earlier vehicle calculation](../shift-check/README.md) assumed
a 118.68 km/h shift and 0.25 s torque interruption, with speed falling from 18,884 rpm to 14,851 rpm.
M01 at 18,961.8 rpm represents 150 km/h in high gear. It is a different operating point from the pre-shift speed.
M02 starts at constant speed with zero current. It cannot establish pull through the shift or a safe handover.

## Settled comparison

| Pitches | Conversion | Iron + cutting | Drag | Adjusted shaft | Peak phase | Highest switch RMS |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 90–150 | 31,529.91 W | 266.83 W | 14.46 W | 31,248.62 W | 141.69 A | 83.62 A |
| 150–210 | 31,531.27 W | 266.84 W | 14.46 W | 31,249.97 W | 141.71 A | 83.62 A |

Each row uses the 50 ns grid and 128 loss samples per pitch over 40.401 ms. Both windows cover all 20 carrier bins.
The eight estimates span 31,245.93–31,254.65 W across both grids, windows and loss sampling rates.
The preceding 12 pitches averaged 31,526.06 W conversion. [Full windows](settled.json) · [Two-pitch means](trend.csv)

![Two-pitch conversion, peak phase current and adjusted shaft power](settling.png)

The final result exceeds the [archived ideal reference](reference.json) by 309.32 W against the field integral,
311.79 W against the 360-step loop and 312.66 W against the 720-step loop.
The controls differ. The ideal case limits each phase to 125.29 A. The switched drive uses encoder timing and 150 A protection.
These comparisons establish neither a converter efficiency gain nor a global optimum.

## Current and rail use

[Per phase and device](currents.csv) · [Rail fractions](rails.csv) · [50 ns samples](pitch.csv)
The highest phase peak across both full histories was 149.679 A during startup. The 150 A trip stayed inactive by just 0.321 A.
Maximum settled switch RMS was 83.6245 A. The highest phase density was 14.890 A/mm² assuming equal current sharing.
Keep the 170 A peak, provisional 100 A switch RMS and 20 A/mm² limits. Explicit gate simulation includes the modeled ripple.

![Final pitch showing four phase currents, phase D conduction paths, DC link and torque](waveform.png)

The final fine window used positive rail commands 44.30–48.71% of the time and freewheel 5.19–9.59% by phase.
Return was commanded about 46.10%. D actually returned current for 39.13%. A and B stayed in conduction.
In the CSV, ns marks the right endpoint. Gates 3, 1 and 0 request +293, −2 and −297 V during conduction.
Phase, link and path currents are in A, flux in Wb·turn. U and L are switches. D1 and D2 are diodes.

## Energy and heat inputs

The final fine window drew 51.704 kW gross and returned 17.260 kW (697.31 J), leaving 34.444 kW net.
Modeled device drops took 540.73 W and winding DC loss took 2,372.14 W. Stored field energy changed by −0.00372 J.
Subtract the [regional iron and cut estimates](iron.csv) and drag only once from conversion. Worst window closure was 0.00411 W.
[Field sample coverage](coverage.json) includes the lead-in, 9,557 samples and a maximum placement gap of 0.0233 A.

## Independent checks

All [140 frozen predictions](freeze.json) passed [direct field comparisons](extrema.csv) across startup, retune and both windows.
Worst linkage difference was 0.0181 mWb·turn and worst torque difference was equivalent to 151.38 W. Minimum eigenvalue was 149.26 µH.
These checks test the local interpolation against the same field physics. They cannot bound material or prototype error.

[Both grids](bridge.json) reproduced 4,202 edges each with maximum timing errors below 100 ns and identical gate and voltage histories
across four carrier origins per grid. The 20 kHz supervisor holds a schedule. Encoder events drive the bridge directly.
[Halving maximum field spacing to 5 µs](refinement.json) over pitches 204–210 changed conversion by ≤0.223 W,
peak by ≤0.00024 A and RMS by ≤0.00080 A. The 100 versus 50 ns conversion spread there was ≤5.28 W.

## Physical uncertainty and next decision

An extra 1.246 kW of total unmodeled shaft debit could erase the minimum observed margin. A loss of just 0.313 kW
could erase the apparent advantage over the archived reference. The observed numerical spread is not a physical error bound.
Steel and edge losses extend beyond fitted data. Hot SiC losses, switching energy, dead time, jitter, AC winding losses,
sharing, pack response, cooling, mechanical tolerances and material variability remain open.

The 4,096-count schedule requires about 1.014 million edges/s, above the existing 400,000-edge/s emulator guard.
The small startup trip margin makes sensing delay and offsets significant. Neither this timing nor physical protection was tested on hardware.
Earlier validation gaps were 15% for aligned inductance and peak linkage and 19.2% for peak torque against a 10–15% target.
Their transfer to H-7.0 remains unknown. No hot boost, recovery or 12 kW continuous rating follows.

**Recommendation for owner review** — retain both conditional anchors. Next, audit the archived screening decisions in M03A
against these higher-fidelity labels and identify which near-threshold rankings change under unresolved losses and timing.
Carry uncertainty through M03A–M03F. Require all six checks and review before M04. No M03 execution, hardware or release.

## Reproduction

Run `python -m pytest -q tests/app/test_m02_receiving.py` and `python -m examples.converter.m02.figures` with the checkout environment.
[Source](../../../../../examples/converter/m02/) · [Checkpoints](archive.csv) · [Resource receipts](cost.csv)
The run charged 107,012.68 of 115,000 seconds including rejected attempts. M01 consumed no additional solver budget.

Archived replay uses local runs/map1 and runs/m02 with the registered source revision in each receipt.
Verify the map checksums and suffix hashes first. The audit loads each 100 and 50 ns suffix once and checks both histories from zero.
The check module separates audit, occupied field checks, loss integration and fine replay. The report module reduces the archives.
These modules require a matching local permit. The public package supports ledger and plot reproduction without raw field caches.

## Registered protocol and diagnostic history

**14,851.2 rpm at 295 V loaded**, after the proposed 18 to 14.3 ratio change. Hold speed constant from a spinning zero-current start.
This test measures sustained numerical behavior at the receiving speed. It excludes torque interruption, inertia, synchronization and shift overshoot.
[Registration](plan.json) · [Archived reference](reference.json) · [Control screen](candidates.csv) · [Owner decision](../../../../reports/m01.md)

### Reference

The same 6.9999 kg H-7.0 machine retains the 59-turn alternating winding, two paths and hot 86.410 mΩ resistance.
Independent integrations of the archived 52-angle field and 360/720-step loops give 30,940.65, 30,938.19 and 30,937.31 W adjusted.
Report differences to all three. Use the lowest ideal estimate for the headline comparison and 30,000 W as the requirement.
The adjusted ledger deducts iron, high cutting allowance and speed-specific drag from conversion. Bridge and winding DC losses count upstream once.

### Control

Keep the r63 20 kHz supervisor, ADC and carrier, 4,096-count encoder, 150 A asynchronous trip, 1 A hysteresis and 600/200 ns edges.
Use the archived receiving-speed turn-on target and match the mean voltage of the two continuously conducting phases with modeled bridge drops.
Rank 25 timing choices by squared error in turn-on and pulse width across one mechanical revolution. Mean onset 18.335°, duration 30.755°.
This selects a starting command without predicting shaft power. The ideal 125.29 A limiter stays separate.

### Acceptance

Two 60-pitch windows at 90–150 and 150–210 cover all 20 carrier bins. Preserve absolute timing, both 100 and 50 ns steps and all four carrier origins.
Require ≤100 ns timing error, ≤5 W balance residual, ≤50 W conversion and adjusted drift, ≤1 A peak and ≤0.5 A RMS changes across grids and windows.
Keep the 1.27 A local support, 1 mWb·turn linkage, 250 W torque-equivalent, positive response, symmetry and independent field checks.
Confirm occupied extrema and halve field spacing for the final revolution. Reject unsupported or unconverged results.

Over both windows require strictly above 30 kW adjusted, ≤170 A peak and provisional ≤100 A RMS per switch and ≤20 A/mm² phase RMS.
Record rail use, every phase and device, returned energy, storage, thermal inputs and the low numerical margin. No analytical ripple added to explicit switching.
Retain the active mass and speed ceilings. Conditional results cannot establish hot 10 s boost, recovery, continuous duty or physical acceptance.
A settled miss remains useful. Stop on a guard for diagnosis. Do not select a different machine.

### Resources

M02 has a separate ceiling of 115,000 wall seconds including failures, pilot, validation and retries. M01 closed at 147,665.10 s.
M01's final 18 pitches took 6,629 s. Scaling by pitch duration gives about 470 s/pitch or 98,700 s for 210 pitches before refinement.
Use one monitored worker on CPUs 8–15, ≤8,500 s per batch, ≥60 GB free disk, existing memory and temperature checks, service interlocks and pause files.
First six pitches capped at 3,900 s. Reforecast before continuation. Store only new rows per checkpoint. No active HIL or deployment.

### Second pilot registration

The [uniform pulse failed](rejected.json) at 1,006,000 ns. Phase D reached 150.012 A in replay against a 148.707 A local center.
The four-current distance of 1.3121 A exceeded 1.27 A during repeated clamp operation. Exclude the trajectory. Charge 945.20 s.
Retain the same motor, bridge, 150 A protection and validity limits. The remaining pilot allowance is 2,954 s.

[Encoder pulse schedule](pulse.json) inserts lower-switch freewheel intervals into the archived 18⅓–50⅔° excitation.
Integrate the missing voltage relative to +295 V in the 720-step loop and center each interval on its local deficit.
Account for 2 V bridge drops and propagation. This matches a voltage integral for continuous conduction only.
An encoder count advances three units of the 2,048-unit pitch. Each phase is offset by 512 units. No sub-count actuation is assumed.

The independent integer counter and production bridge must duplicate the coupled gate history on both grids.
Reject unscheduled comparator activity for diagnosis. No prescribed current or imposed torque enters the field solve.
The first schedule and failure stay separate. The second candidate starts from zero current.

### Pilot decision

[Six pitches passed](pilot.json) on both grids. Conversion rose from 21.100 to 28.448 kW across the two-pitch means.
The last peak was 121.31 A. A building transient cannot decide the adjusted shaft gate.
Charge 3,388.23 s including the rejection. Continue with the second schedule unchanged.

At 407.17 s/pitch, 204 more pitches project to 83,063 s plus 12,460 s for 15% growth and 10,000 s for validation.
That totals about 108,912 s against 115,000 s. Expect another 3 GB of checkpoints with 8.53 GB above the storage floor.
Stop on a failed guard. Preserve each validated two-pitch block. Reload prior suffixes once into an exact time grid.

### Restart checks

Independent review found that a scheduled freewheel exit between 149 and 150 A could spuriously hold the comparator.
[Corrected implementation](implementation.json) separates scheduled intervals from the trip latch. Both grids stayed well below 149 A.
Require identical gate and duty histories from zero before reusing the pilot. The voltage schedule remains pinned.
The 20 kHz supervisor holds parameters fixed. ADC samples do not control these encoder edges. Validate carrier origins on the full histories.

### Retune after pitch 38

The [field guide](trim.json) reached 150.400 A on D before pitch 40. Reject that branch. The last accepted pair converted 31.919 kW.
The C and D peaks reached 145.05 and 149.68 A with nonconducting intervals in both phases. A and B stayed below 137 A.
At the 25.625 ms supervisor tick extend C freewheel by two encoder counts and D by four plus three counts.
That removes 0.58 and 2.04 mWb·turn of excitation per pitch respectively before current response. Leave A and B unchanged.

Preserve the zero-current start, the first 38 pitches and all timing guards. No pulse edge occurs at the schedule update itself.
Retain the original two measurement windows. Check pre-window drift separately. Exclude the failed partial block.
17,511.75 s charged. At 435.25 s/pitch, 172 more pitches need about 74,863 s, leaving 22,625 s for cost growth and verification.

### Local magnetic resolution

The retimed 100 ns replay [stopped at 26.2508 ms](extinction.json), 1.27915 A from the model center.
In the 10 µs cell containing D extinction, its replay current was 0.389 A against a 1.459 A center.
Bisect intervals longer than 5 µs containing a fall to zero. Solve the midpoint directly and freeze and independently test both children.
Keep 1.27 A, both grids and the schedule unchanged. Reuse only verified parent cells. Charge the 902.83 s interruption.
