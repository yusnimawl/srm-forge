# Reconciliation and reproduction

The [decision](README.md) compares a periodic ideal current limiter
with a sampled converter started from zero. The two paths have different
initial conditions, voltage laws and trajectory representations. No
evidence of a phase swap or a turns or power scaling error was found.

## Identity checks

The six [archived file hashes](../m01/manifest.json) match.
The [ideal reference replay](../../../../../examples/converter/r8/audit.py)
compares the 52 loaded field rows to the saved registration. H-7.0
uses an 8/6 machine, 59.6678 mm stack and 6.9999 kg active mass.

| Quantity | Both simulations |
| --- | --- |
| Supply and speed | 295 V loaded, 18,961.8 rpm |
| Conductor | Aluminium 1350, 3.01099 mm² per path, two parallel paths |
| Winding | 59 turns per pole, 86.410 mΩ per phase at 120 °C |
| Phase definition | Total current before sharing, ABCD spaced by 15° mechanical |
| Alignment | Phase A at zero, 60° mechanical pitch, six electrical cycles per turn |
| [CCW winding order](../high-speed-phase/poles.csv) | A+, D−, C+, B−, A−, D+, C−, B+ |
| Command | 17.5° to 48.1667° mechanical, or 285° through zero to 109° electrical |
| Phase ceiling requested | 125.29 A |

## Linkage and torque

Both [ideal](../../../../../src/srmapp/drive/coupled.py) and
[switched](../../../../../examples/converter/r5/field.py) cases apply
59/(2 × 20) = 1.475 times terminal current to the reference winding.
Scale reference linkage by 1.475 and tangent by 1.475².

Add 36.889 µH terminal end inductance on each diagonal, including
the corresponding linkage and stored energy. Its angle-independent
energy makes no torque contribution. Both use the same nominal
1,248-division mesh. Pointwise identity of every mesh was not tested.

The ideal field mean uses Arkkio torque. Switched interpolation
uses coenergy derivatives. Both take positive mechanical speed
and compare torque times speed with flux work. This cross-check
does not eliminate differences in field resolution or model error.

## Different starts and voltage laws

The [ideal solver](../../../../../src/srmapp/drive/joint.py) starts
periodically at [27.10, 99.07, 111.40, 9.78] A. It applies ±295 V
with instantaneous limiting or blocking. Both 360- and 720-step
flux integrals reproduce adjusted power within 15.31 W of the field.

The [switched startup](../m01-r40/README.md) begins at zero current
and flux at speed. Carry phase state, integrator and gates between
blocks. Candidate voltages are +293, −2 and −297 V. Negative current
is prohibited. Use the actual phase voltage when blocked for flux work.

For the ideal loop use the original left-end resistance term and
midpoint current for work. For the switched case integrate linear
current squared and subtract the change in magnetic storage. Neither
bridge nor DC heat is deducted from converted work a second time.

## Voltage integral

The unit mWb·turn equals one volt millisecond. For each phase take
63 complete original drive windows and the following 100 µs. Integrate
candidate voltage with fractional endpoints. The signed shortfall
is the required ideal integral less the commanded integral.

The ideal reference integrates actual terminal voltage including
limiting and open phases. Candidate values assume conducting rails.
The post-off metric uses the −295 V return rail as reference. Neither
metric reconstructs new diode blocking or predicts dynamic current.

The first analysis wrapped the cumulative integral modulo a pitch,
losing resistive work in B and C. Retain its 24.52 s charge and
exclude its data. The corrected analysis integrates across the wrap
and independently sums resistance at the original time samples.

## Replay checks

The screen uses [the production bridge](../../../../../src/srmsil/c/sim/srm_converter.c).
The independent [PI implementation](../../../../../examples/converter/r53/frozen.c)
samples the prescribed trace, updates from the latest ADC value,
queues the requested delay and uses the absolute triangular carrier.

Start at the saved 1.375 ms checkpoint. For nonbaseline cases the
prefix before pitch four lets the integrators reset outside excitation.
There is no simulated acceleration, magnetic propagation, new settling
window or additional carrier offset. Only switching schedules change.

The 50 and 100 ns common cases agree within 0.015 mWb·turn in mean
signed drive deficit. The synchronized 80 kHz midpoint at 6.25 µs
is only representable on 50 ns here. Five ideal cases also use the
360-step current archive and differ by less than 0.002 mWb·turn.

## Timing assumptions

Single-clock comparisons retain the 25 µs time origin modulo the
affected period. A direct-update register can change duty mid-carrier.
The 5 µs and 25 µs scenarios assume such support. The zero-delay
case is an analytical reference. Actual hardware latency is unmeasured.

For predictive control add speed times latch latency plus half the
control period to the sampled mechanical angle. For hardware compare,
advance each threshold by half an encoder count plus its own propagation
angle. Assume constant speed and an independent digital angle comparator.

The clamp reads prescribed current on the bridge grid, freewheels at
125.29 A and re-enables at 124.29 A within the pulse. It assumes an
ideal comparator followed by gate delays. Real sensing, blanking,
noise and protection delays could change overshoot and duty.

The full-request fraction for hardware events describes the supervisory
request before clamping. The edge count measures phase gate-code changes.
No SiC part, switching energy, junction temperature or pack model was
selected. A faster clock cannot be recommended from voltage error alone.

## Static benchmark

[Pattern reuse](../m01-r52/README.md) retained cold Newton starts,
four sensitivities, fresh numeric factors and independent fields.
The native residual uses the same library knots, cubic coefficients,
small-signal behavior and tail. All code stays in the diagnostic tree.

The [48 solves](profile.csv) include six additional pairs and alternate
mode order. Each field is checked against its archived hash-bound
control. No changes to the engine, map caches, mesh, torque conventions
or tolerances. Solver timings include postprocessing, excluding mesh startup.

Worst absolute differences were below 2.4 × 10⁻¹⁶ Wb·turn, 2.8 × 10⁻¹⁶ H,
1.3 × 10⁻¹³ N·m Arkkio, 8.4 × 10⁻¹¹ N·m virtual work and 10⁻¹⁴ J.
This establishes matched numerical behavior on the registered pairs.
It supplies no magnetic evidence for the proposed current path.

Placement time fell from 41.21 to 31.36 s and validation from 41.46
to 26.79 s. Apply the ratios separately to r50 costs. Keep startup,
other overhead, replay and the whole reserve. Effects of warm starts,
host load and new support repairs remain uncertain.

## Reproduce locally

From the repository root in the project environment, regenerate the
ledger, interaction table, forecast and plot. Reproduce the proposed
case from [published ideal samples](ideal-current.csv) using GCC.
These commands need no private caches or new magnetic fields.

```bash
python -m examples.converter.r53.report
python -c "from examples.converter.r53.report import replay_public; print(replay_public('compare_clamp'))"
python -m pytest -q tests/app/*r51.py tests/app/*r52.py tests/app/*r53.py
```

The [runner ledger](cost.json) pins the four private batches and
includes unsuccessful analysis time. Historical invocations used
the project environment, CVXOPT 1.3.3, one BLAS thread and existing
locks, queue, temperature, throttling, disk and memory guards.

| Batch | Guarded invocation at the recorded commit | Wall s |
| --- | --- | ---: |
| Initial benchmark | `taskset -c 8-15 python -m examples.converter.r51.benchmark` | 130.42 |
| Combined benchmark | `taskset -c 8-15 python -m examples.converter.r52.profile` | 157.97 |
| Withdrawn integral | `taskset -c 8-15 python -m examples.converter.r53.analyze` | 24.52 |
| Corrected screen | `taskset -c 8-15 python -m examples.converter.r53.analyze` | 33.23 |

The private batches are single-use. The [case registry](../../../../../examples/converter/r53/cases.csv)
separates alternatives from the frozen regression. Raw traces stay local.
228 focused checks passed with CVXOPT. Ruff and the engine digest passed.
