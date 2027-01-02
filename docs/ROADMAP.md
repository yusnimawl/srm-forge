# Bike motor roadmap

**Find the lightest motors that can deliver a range of shaft powers, and show
how much confidence each prediction deserves.** Keep the radial switched
reluctance motor, planetary gearing and 20,000 r/min ceiling. Report the
best supported options for the tested duties, including what limits each one.

The owner set this direction on 20 December 2026. The sequence below is an
engineering proposal. The [earlier roadmap](superpowers/specs/2026-10-12-roadmap-r1-r10-design.md)
keeps the original milestones. No search setting or order condition changes here.

## Active Rev B sequence · 2 January 2027

[M01](reports/m01.md) is complete as a conditional numerical study. Physical acceptance remains open.
[M02](validation/drive-lab/feasibility/m02/README.md) reached 31.250 kW adjusted at 14,851.2 rpm and 295 V on the same hardware with retuned control. Owner accepted the conditional numerical result at f99b908. PR #80 remains unmerged.
Carry all M01 and M02 uncertainties into M03A–M03F. Keep both anchors separate from shift dynamics and hardware ratings.

M03A audits screening decisions. M03B builds paired evidence. M03C measures missed designs and rank errors.
M03D promotes uncertain candidates. M03E compares sequential and joint search. M03F reviews all six reliability checks.
M04 stays blocked until all six checks pass and the reviewer records PASS.

The owner accepted [M03A as an audit and M03B as partial](validation/m03-1/README.md) at b1e1b7b. Only the [M03B follow-up](validation/m03-1/r2/PLAN.md) is active on draft #81. M03A reconciled all 600 records. M03B is partial with 21 numerically valid pairs in two families.
Preserve the 300 blind audit designs. No screening change or physical acceptance. M03C needs a new owner decision.

## Compare shapes at equal torque

Keep the lightest reference, Open slot for smoother torque and G1 · 04 for
saliency. The [screening experiment](validation/shape-lab/summary.md) varied
diameters, stack, pole arcs, flanks and holes. Browse Shapes in SRM Web.

The [drive and cut trial](validation/drive-lab/summary.md) added Field cut.
At equal stack it saves 188 g over Open slot. Its apparent 30 kW base-speed
pass disappeared at 32 angles. The common 20 kW pulse leaves repeated duty
and the maximum shaft power open.

The [retuned drive](validation/drive-lab/refinement.md) keeps Open slot as
the power reference. With 12% reserved, it just covers a 30 kW request at
base speed. The margin is only 59 W. Check bus voltage, device current
headroom and map resolution. Field cut still leads slightly in kW/kg.

Next, check the intermediate speeds and repeat with realistic bus drop and
switching margins. Compare losses at equal delivered power and evaluate
repeated duty before choosing a drawing. Keep the [sheet and assembly
checks](research/2026-12-21-bike-laminations.md) in the decision.

## Winding decision

Keep alternating as the reference. Compare grouped and alternating at the
same two speeds before choosing a connection for further work. The
[archive replay](validation/coupling/polarity-iron-loss/summary.md) reproduced
both alternating strokes. The long comparison and cancelled heat rating stay paused.

| Reference case | Use it for | Keep separate |
| --- | --- | --- |
| 355 V, Study H, 9.04 kg | Verify the fixed winding and isolate polarity effects | Neither stroke gives a thermal rating. The iron alone weighs 8.04 kg. |
| [300 V bike preset](../examples/bike_search.json) | Reconcile the [47, 46 and 60 turn records](reviews/2026-12-20-recovery-review.md#winding-identity-at-300-v) before repeating a rating | Keep the boost case separate. |
| [295 V proposal](archive/2026-12-15-srm-forge-recovery.md) | Explore sensitivity to a lower bus voltage after the operating conditions are specified | Treat 7 kg active mass and 30 kW for 10 s as comparison points. |

Keep the [8.08 kg candidate](reviews/2026-12-20-recovery-review.md#check-the-current-after-coupling)
for a separate thermal check. Its two estimates exceed 30 kW and its highest
phase reaches 20.92 A/mm². Flag the miss against Study H's provisional
20 A/mm² screen. Its ten-second capability remains unknown.

For higher-current trials, specify the RMS cap explicitly and retain the
device limit including ripple. Check torque gained per extra ampere and
losses as the iron saturates. Decide usable duration from the winding hot
spot, cooling, initial temperature and repeated duty. Keep each trial separate.

## 1. Establish what the model can support

| Check | Evidence needed before advancing |
| --- | --- |
| Replay | Compare the fixed setup, map identity, resistance, ripple limit and full request to the archive. Record each difference. An automatic winding choice starts a new case. |
| Torque and current | At each speed use a periodic joint solution at full coupling. Check applied voltage, flux, current including ripple and RMS density. Keep unsettled points unresolved. Record a settled torque miss as a miss at those controls. |
| Numerical error | Compare field torque with closed-loop electrical work. Refine angle sampling and mesh independently on decision-critical cases. If the winner changes or a margin crosses zero, report the range and resolve that uncertainty first. |
| Loss | Compute regional iron watts from all four currents. Compare grouped at imposed alternating currents and again with its own drive. Report the torque difference. Compare efficiency only at matched output with a consistent loss budget. |
| Physical accuracy | Compare measured and predicted flux, torque, electrical input, losses and temperature at matched conditions. State the test range, uncertainties and any missing measurements. Keep predictions outside that range provisional. |

The [validation record](validation-report.md) has gaps of 15% for aligned
inductance and peak flux linkage and 19.2% for peak torque against a 10–15%
target. These reference-machine errors cannot supply a correction factor for
this motor. A successful replay alone cannot establish physical accuracy.

## 2. Find the attainable range

1. Specify the wheel torque and speed range, gearing, bus under load, phase
   and pack limits, cooling, starting temperature, peak duration and recovery
   cycle for each scenario. Record unknowns and vary them separately.
2. Sweep ratios, geometry, stack length, pole counts, windings and cooling.
   Keep self-starting and mechanical limits. Use magnetic envelopes to
   shortlist. Include near misses to check whether screening discarded a useful design.
3. At fixed hardware and voltage, tune firing angles and current across the
   required speed band. Bracket achievable torque with settled trials. Record
   the best demonstrated point and the next failed trial with its cause.
4. Compute shaft power from the supported torque at each speed. Replace the
   screening allowance with a reconciled loss budget. Check continuous operation
   and the full peak and recovery cycle from the stated initial temperatures.

**Deliver one table per scenario.** Show active kg, peak and continuous shaft
kW and kW/kg, worst speed, hot spot, current and mechanical margins, limiting
factor, uncertainty and evidence links. Keep the options that trade lower
mass for more power. Show separate rows for screening, full simulation and tests.

**Stop when** each reported option has a reproducible setup, a supported
duty range and a stated limit. If none qualify, report the best tested points,
what failed and the smallest change worth testing next. Leave untested regions
open. A finite search cannot prove a global maximum.

## 3. Decide whether to build

Preserve the [supplier order conditions](HANDOFF.md#67-full-accuracy-finalists-and-the-supplier-order-gate).
Complete the ratio and cooling search. Confirm the top three to five at full
resolution, including heat, coupling, rotor stress, gap closure with side pull,
critical speed, shaft and bearings. Record unresolved risks for the owner.

Keep the [project limits](../src/srmapp/limits.py) visible. Check the
[rotor safety factor](../src/srmcore/post/rotor_stress.py) against 1.5 at
1.2 times top speed, bending speed against 1.3 times top speed with bearing
stiffness, and gap closure against half the gap.

No supplier order is approved. Car work and a tool pitch follow the bike.
Prioritize solver, search and interface work when it changes one of these decisions.
