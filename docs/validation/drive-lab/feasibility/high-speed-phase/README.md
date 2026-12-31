# Study H at 150 km/h and the four phase currents

**Power passes at this steady point.** At 295 V, H delivered 34.929 kW shaft in the coupled model.
The lowest estimate after extra cutting losses was **34.858 kW**. That leaves **4.858 kW** above
the boost target and **7.212 kW** above level-road demand. Duration remains open.

**Phase D still has the highest DC winding loss.** Identical commands produce unequal currents
when the model includes all four phases. The winding signs and mutual inductance support that
explanation. The checks found no indexing error. Preserve the four heat inputs separately.

[Power](power.csv) · [Per-phase values](phases.csv) · [Diagnostics](diagnostics.csv) · [Numerical record](result.json) · [Earlier study](../README.md)

## Top speed

At 150 km/h, 1,326 wheel rpm × 14.3 gives 18,961.8 rpm, leaving 1,038.2 rpm below 20,000.
Keep 18 → 14.3 for review. Its nominal receiving point is 14,851.2 rpm.
The [14,708 rpm check](../shift-check/README.md) belongs to 20 → 15.

| Shaft power | Field torque | 360-step loop | 720-step loop | Minimum margin over 30 kW |
| --- | ---: | ---: | ---: | ---: |
| Nominal W | 34,928.79 | 34,944.10 | 34,943.66 | +4,928.79 |
| Upper cutting loss W | 34,858.21 | 34,873.51 | 34,873.08 | +4,858.21 |

The three estimates span 15.31 W, inside 50 W. The upper cutting case subtracts another
70.58 W from each. All three must strictly exceed 30 kW. The road test independently requires
27,646.13 W at the shaft. It uses 300 kg, CdA 0.55 m², air density 1.20 kg/m³,
rolling coefficient 0.015 and 93% drivetrain efficiency. The nominal road margin is 7,282.66 W.

At 295 V the accepted H points gave 31.002 kW at 14,851.2 rpm and 35.583 kW at 19,890 rpm.
[Linear shaft-torque interpolation](comparison.csv) predicted 34.965 kW at 18,961.8 rpm,
36.57 W above the new field result. Agreement at one point cannot validate the entire interval.

### What the drive had to do

The rank-zero search selected 17.500° on, 48.167° off and 125.29 A in continuous conduction.
At 720 steps, 97.64% of phase steps used a rail and 2.05% clamped current.
The 420 V, 20 kHz ripple rule gives 169.936 A peak, leaving just 0.064 A to the device limit.
Maximum phase RMS density was 13.275 A/mm², leaving 6.725 A/mm² to the limit.

Mean field torque of 17.713 N·m gave 35,172.00 W electromagnetic. Subtract 216.06 W regional iron
loss and 27.14 W drag once to get 17.590 N·m shaft torque. Adding 1,898.45 W DC winding loss
to converted power gives 37,070.45 W modeled input, or 125.66 A ideal average DC-link current.
The uncorrected independent-phase estimate was 37,698 W electromagnetic.

The 52-position field settled at full coupling after four passes in 420.99 s.
Relative current change was 0.0000368 and flux residual 0.000184 against limits of 0.005 and 0.01.
Loss calculation took 41.70 s. The single command took **7 min 47.062 s** on 23 December 2026.
No guard interrupted the run. Both traces closed, respected signed voltage rails and switching
modes and showed no clipped tail. All reported points share model assumptions.

## Where the winding heat goes

| Phase | 14,708 rpm RMS A | DC loss W | 18,961.8 rpm RMS A | DC loss W |
| --- | ---: | ---: | ---: | ---: |
| A | 73.9694 | 472.79 | 69.9760 | 423.12 |
| B | 81.4065 | 572.64 | 70.7913 | 433.04 |
| C | 81.9638 | 580.51 | 75.3099 | 490.08 |
| D | 85.2191 | 627.53 | 79.9413 | 552.21 |

At 14,708 rpm the RMS span is 11.25 A, or 13.95% of mean RMS. D dissipates 32.73% more than
A and 11.39% more than the mean. Dividing 2,253.47 W equally would assign D only 563.37 W,
understating its heat input by 64.17 W. At top speed the span is 9.97 A or 13.47%.
D exceeds A by 30.51% and the mean by 16.35%. Equal allocation would miss 77.60 W on D.

![Loss by phase at five steady speeds](losses.png)

D leads in DC loss at all six audited records, including both grids at 14,000 rpm.
At 19,890 rpm B has the lowest loss. The ranking can change with operating point.
These numbers describe heat sources at fixed resistance. They cannot identify the hottest winding.

### Why identical commands give different currents

![Original waveforms and traces aligned to their firing windows](currents.png)

At 14,708 rpm the aligned current spread peaks at 55.40 A near 29.5°, during phase overlap.
At top speed it peaks at 34.64 A near 32.08°. At the same local angle, other phases
can add or oppose flux. That changes the rise of current under the same commanded voltage.
At 14,708 rpm D clamps for 31.53% of the pitch, versus 12.78% for A.

At 30° local angle, the [incremental coupling](coupling.csv) to the next phase is −63, +131,
+235 and +87 µH in A–D order at 14,708 rpm. At top speed it is −28, +112, +169 and +65 µH.
The corresponding top-speed flux corrections are +2.46, −10.19, −1.68 and +2.82 mWb-turn.
These differences from the single-phase map include cross-saturation and map error.
The replay cannot isolate one mutual term or prove the physical motor will show the same split.

### What the replay ruled out

- At zero coupling the largest aligned difference was below 7 × 10⁻¹¹ A. Restoring full coupling reproduced all twelve stored traces exactly in current. This changes the entire correction, including incremental self inductance.
- Consistent relabeling changed no switching mode. Maximum discrepancies were 8.35 × 10⁻⁹ A in waveform, 1.50 × 10⁻⁹ A in RMS and 1.68 × 10⁻⁸ W total DC loss.
- [Doubling time resolution](resolution.csv) changed each phase RMS by at most 0.0037 A. At 14,000 rpm, 52 versus 104 field positions at identical controls changed it by at most 0.0125 A. Neither comparison refines the spatial mesh.
- The replay threshold of 0.0001 A sits below both grid effects and above numerical noise. The 10⁻¹⁰ H reciprocity check is tiny against tens of µH. The worst asymmetry was 9.29 × 10⁻¹⁶ H or less.
- Across all traces the terminal-to-initial flux mismatch stayed below 2 × 10⁻¹² Wb-turn against 1.13 × 10⁻⁷ allowed. Signed rail errors stayed below 10⁻¹¹ V. Flux work with the actual terminal flux agreed with the periodic-loop convention to within 0.000001 W.

## Can the split be an indexing error?

The [mesh export](poles.csv) gives the counter-clockwise flank signs in pole order
**A+, D−, C+, B−, A−, D+, C−, B+**. The other flank reverses each sign.
A one-pole rotation changes six signs and preserves two. No single reversal restores
the whole winding. Equal phase commands therefore do not imply equal magnetic surroundings.

The [pole generator](../../../../../src/srmcore/topology/radial.py) numbers poles counter-clockwise.
[Winding construction](../../../../../src/srmcore/physics/winding.py) and the
[stroke solver](../../../../../src/srmcore/maps/stroke.py) both give columns A, B, C, D.
The 20-turn reference uses 1.475 times phase current to reproduce 59 turns in two paths.
The phase resistance already accounts for both paths. Equal current sharing remains an assumption.

The [joint model](../../../../../src/srmapp/drive/joint.py) delays circuit j by j × 15° mechanical.
Each record spans one 60° pitch with no repeated endpoint. The audit shifts each trace back
by j quarters of a pitch. The quarter pitch occupies 13, 26, 90 or 180 samples on the four grids.
This preserves RMS. Terminal flux supplies the voltage on the last step.

For a new origin, new circuit j takes old circuit (j + 1) mod 4 at sample (k + N/4) mod N.
The same transformation applies to current, flux and both inductance axes. The angular grid
starts at zero in the new frame. Inverting that change after replay tests the indexing
and firing convention. It leaves the physical winding unchanged.

## Limits and next experiment

**Proposed next check, pending review.** Replay only 18,961.8 rpm on 295 V with an explicit
20 kHz switching model and the intended device drops, dead time and current sampling.
Keep the motor and commands fixed. Reconstruct per-switch peak and RMS and DC-link current.
Stop after this point. Require peak ≤170 A, actual switch RMS within its rating and adjusted
shaft power above 30 kW. Missing device data or unresolved switching leaves this check open.

The results support isolated steady points on the model. They do not establish a ten-second hot
boost, cooldown between boosts or continuous operation. The separate 12 kW continuous gate remains
open. At 120 km/h the assumed road load needs 14.72 kW. Switch RMS and battery limits remain unknown.
The ideal DC-link average cannot establish either limit.

Iron loss extrapolates beyond the material fit. Cutting allowance does not cover that uncertainty.
The model omits AC winding and converter loss. A 0.1 g mass margin offers essentially no build tolerance.
A [separate validation motor](../../../../validation-report.md) showed 15% differences in aligned
inductance and peak flux linkage and 19.2% in peak torque against the 10–15% target.
Those results do not bound this motor's accuracy. No hardware release follows.

## Inputs and reproduction

The evaluator was [4f8bd82](https://github.com/yusnimawl/srm-forge/tree/4f8bd823063287f7b9694b1d065755fb56e582af).
The stored H record, design hash `7a2c586a1c28c54a`, original map provenance `09550ade454c42bd` and
winding matched. The 8/6 motor uses alternating polarity, 59.667814 mm of stack and aluminium 1350.
Active mass including end turns is 6.9999 kg. Phase resistance is 0.08641005838 Ω at 120 °C.

The runner used a fresh private directory. Preflight found no matching case. The queue was idle,
locks were free and pause flags clear. Starting conditions were 48 °C, 202 GB free disk and
29 GB available memory. Five workers used CPUs 8–15. [File hashes](hashes.csv) identify the input
records. Raw fields, traces, private setup files and caches stay on the runner.

<details>
<summary>Commands, units and test coverage</summary>

Run from the isolated checkout using the service environment. BASE supplies the read-only inputs.
The coupled command runs one field case or returns its saved record. The [audit](../../../../../examples/capability/phase_audit.py)
uses the resulting files, original maps and mesh metadata. Use an unused destination for each replay.

```bash
source "$BASE/.venv/bin/activate"
export OUT="$PWD/runs/h-18961p8-phase"
export PYTHONPATH="$PWD:$PWD/src" OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1
cmp docs/validation/drive-lab/feasibility/motors.json "$OUT/motors.json"
taskset -c 8-15 python -m examples.capability --base "$BASE" --out "$OUT" coupled H-7.0:295:18961.8:0:1:52
python -m examples.capability.phase_audit --archive runs/map1 --shift runs/shift-14708 --dest "$OUT/review"
python -m pytest -q -m "not slow" tests/app/test_phase_audit.py tests/app/test_motor_capability.py tests/app/test_drive_joint.py tests/app/test_drive_coupled.py tests/app/test_block_a.py tests/test_import_rules.py tests/app/test_app_layering.py tests/maps/test_engine_revision.py
python tools/engine_digest.py
```

[Per-phase data](phases.csv) use phase amperes. Steps equal to field positions identify the coarse
grid. Its switching fractions are blank and edge currents are interpolated. The dense grids record
the mode starting at each step. Time follows angle with dt = 60 / (6 × rpm × steps) seconds.
Density uses both paths. DC loss per phase equals phase resistance times mean squared current.

The [tests](../../../../../tests/app/test_phase_audit.py) include a symmetric joint replay,
an incorrect one-column time shift with unchanged RMS, a misindexed inductance matrix,
a duplicate endpoint and checks of the exported powers without private files.
The full fast suite runs on GitHub for Python 3.12 and 3.14.

</details>
