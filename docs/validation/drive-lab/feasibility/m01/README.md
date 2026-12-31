# M01-r1 · Can the 295 V switched drive clear 30 kW?

**Unresolved. The local magnetic approximation failed during startup.** At 18,961.8 rpm
both time steps detected a nonphysical current response at 1,144.1 µs. Three fresh
nonlinear field checks all exceeded the flux and torque tolerances. **Awaiting owner review.**
Keep the motor, windings and controls fixed until the field model can represent these states.

[Manifest](manifest.json) · [Numerical results and matrices](result.json) · [Field checks](field.csv) · [Time steps and power](startup.csv) · [Trace](trace.csv) · [Gate edges](edges.csv) · [Devices](devices.csv) · [Phases](phases.csv)

![Phase currents, smallest incremental eigenvalue near the failure, and three independent field comparisons](diagnostic.png)

## Decision at the review hold

| Requirement | Verdict | Evidence |
| --- | --- | --- |
| Magnetic validity | **Miss** | Maximum flux error 34.61 mWb·turn against 1.00. A negative incremental mode makes inversion unreliable. |
| Strictly above 30 kW shaft for 10 s | **Unresolved** | No settled switched power, hot-start duration or recovery evidence. The prior ideal limiter gave 34.858 kW adjusted. |
| Switch peak ≤170 A | **Unresolved** | 77.06 A observed through a B switch in the 50 ns fragment. The largest phase current went through C return diodes. |
| Provisional 100 A switch RMS | **Unresolved** | Highest partial-window value 29.45 A. Device, gate drive and junction temperature unspecified. |
| Phase RMS ≤20 A/mm² | **Unresolved** | Highest partial value 6.33 A/mm² assuming equal branch sharing. |
| Pack and thermal limits | **Unresolved** | Stiff loaded bus only. No source, capacitor, sag, regeneration limit, switched iron or AC winding estimate. |
| Active mass ≤7 kg and speed <20,000 rpm | **Pass at nominal inputs** | 6.9999 kg leaves 0.1 g before tolerances. Speed headroom 1,038.2 rpm excludes overshoot. |

No settled shaft margin can be assigned or compared with the old margin. Continuous 12 and
15 kW and road demand at 120 km/h remain separate questions. No hardware was tested.

## What failed

The archived field follows a continuously conducting, current-limited trajectory.
Starting the sampled bridge at zero current moves far away from it. The local model
keeps angular corrections and signed mutual terms from that old trajectory while
changing each phase's self response. Its 481.19 A map range alone cannot ensure validity.

| Probe at 50 ns | Mechanical angle | Smallest local / FE eigenvalue, µH | Max flux difference, mWb·turn | Local / FE torque, N·m |
| --- | ---: | ---: | ---: | ---: |
| Near phase C peak, 859.522 µs | 37.7885° | 111.31 / 314.63 | 34.61 | −13.696 / −8.446 |
| Before stop, 1,143.493 µs | 10.0962° | 39.75 / 292.79 | 12.28 | 6.540 / 9.635 |
| Frozen neighbor | 10.3846° | **−35.24 / +204.23** | 18.47 | 4.474 / 8.746 |

The first two probes interpolate the trace at preceding mesh ticks. The third holds the last
stored vector [38.83, 61.98, 67.20, 0] A at the next tick. It is an off-trajectory check.
Fresh four-phase nonlinear solves used the same mesh and winding. Instantaneous torque
differences correspond to 6.15–10.43 kW at this speed, beyond the 250 W check.

Doubling the interpolation grid from 1,040 to 2,080 rows preserved the three eigenvalues
to 0.01 µH. Both grids use the same 52 corrections. The new solves independently check
the approximation within the same field engine. They provide no mesh convergence or
measurement evidence. Clipping the negative eigenvalue would leave the flux errors.

## What the startup trace measures

| Step | Last saved time | First nonpositive eigenvalue | Phase C crest | Final minimum eigenvalue | Work discrepancy |
| --- | ---: | ---: | ---: | ---: | ---: |
| 100 ns | 1,144.30 µs | 1,144.10 µs | 85.50 A | −22.43 µH | 0.018 W |
| 50 ns | 1,144.40 µs | 1,144.10 µs | 85.21 A | −23.16 µH | 0.006 W |

Each row records the state before an integration step. The full matrix becomes indefinite
before the constrained Newton solver rejects a pivot. The voltage and charge calculations
use intervals between saved endpoints. Final extra transitions are excluded.
These are diagnostics from an invalid approximation, including times before the stop.

At 862.05 µs, C reached 85.21 A with both gates off. The 50 ns bridge drew −77.68 to
+90.35 A, mean +28.96 A and RMS 46.11 A, returning 1.809 J while taking 9.775 J net.
These are bridge quantities. Pack current, capacitor ripple and bus excursions remain open.

| 50 ns mean over the fragment | W |
| --- | ---: |
| Net link input | 8,541.742 |
| Assumed path conduction | 175.484 |
| Terminal work rate | 8,366.258 |
| DC winding heat | 308.936 |
| Magnetic energy increase per second | 2,148.275 |
| Flux work less storage / coenergy derivative | 5,909.047 / 5,909.042 |

The ledger integrates linear current and its square across each interval, including off-time.
Flux work sums mean current times linkage change and removes the change in stored energy.
Conversion also follows the angular change of coenergy at fixed current. The same surrogate
feeds both calculations. Closure within 5 W checks arithmetic only. No shaft value follows.

[Trace](trace.csv) retains one row per µs plus changes, extrema and the final µs.
Gate codes 0, 1, 2, 3 mean off, lower, upper, both. Candidate conducting voltages are
−297, −2, −2, +293 V with signed link multipliers −1, 0, 0, +1. At extinction,
a blocked phase retains induced linkage. The listed path voltage assumes conduction.

## Fixed experiment

Study H `7a2c586a1c28c54a` uses a 59.668 mm stack, JFE 10JNEX900 cores,
59 turns per pole and two parallel aluminium 1350 paths. The legacy mass key
`copper` denotes all winding metal, including end turns. Resistance is 86.410 mΩ
per phase at 120 °C. Both links to the 295 V rails use the loaded voltage once.

Phase j uses (mechanical degrees − 15j) modulo 60, from alignment. The archived
17.5° to 48⅙° window maps to 285° through 109° electrical from unalignment.
The command is 125.29 A. The previous 169.936 A analytical estimate included a
420 V ripple allowance that is excluded from the switched computation.

The [worker](../../../../../examples/converter/worker.cpp) advances all four currents
together with trapezoidal resistance, signed 4×4 increments and unilateral conduction.
The local linkage is w times the single-phase map plus G + M(i − i₀). It uses the
symmetric incremental correction and the matching current integral for coenergy.

[Configuration](../../../../../examples/converter/m01.json) separates PWM, ADC and
controller rates. Each was 20 kHz here. The carrier runs across pitches (10.55 cycles
per pitch). ADC and execution start at 25 µs. Sampling is simultaneous, 12 bits over
0–601.48 A, 4,096 counts/rev, no filtering or jitter. Execution reads the latest sample.

Soft chopping holds the lower switch on inside the window. A sampled PI uses
3.395 V/A and 542.93 V/(A·s), conditional integration and 0–1 duty saturation.
New commands apply after 50 µs, including sampled commutation. Outside the window
the integral resets and both switches turn off after the delay. Duty −1 denotes off.

The SIL C bridge uses center-aligned PWM, 500 ns turn-on blanking plus 100 ns rise,
200 ns fall and 1 V per conducting device. All 58 effective transitions per trace
matched those delays. Both-on excitation is intentional. The values are assumptions
for a SiC MOSFET concept. Part, gate resistance, operating curves and parasitics are unknown.

## Checks and stop boundary

The [archived audit](../high-speed-phase/README.md) reproduced 36 input hashes and
11 outputs byte for byte. Top speed settled in four passes. Both grids closed within
7.1 × 10⁻¹⁴ Wb·turn at ±295 V. RMS currents were 69.98, 70.79, 75.31 and 79.94 A.
Field and loop shaft estimates were 34,928.79, 34,944.10 and 34,943.66 W (15.31 W spread).

The old minimum less 70.58 W extra cutting allowance gave 34,858.21 W.
The old 216.06 W iron estimate includes extrapolation above 1.3 T, separately from
cutting. Neither that iron estimate nor the old drag or winding heat was reused for
switched shaft power. At 14,851.2 rpm the archived adjusted check was 30,937.31 W only.

The nonideal pilot triggered review. Only a smaller time step, angular interpolation
checks and three static field probes followed. No additional switched baseline, carrier
offset, 32-pitch window, settled torque ripple, 50 W shaft comparison, source model or
loss study ran. The ideal bridge paths were exercised with a synthetic inductor.

## Reproduction and review

From the isolated checkout, use the repository virtual environment. `BASE` points to
the service checkout containing the original caches. `M` holds the private M01 data.
The report command reads saved traces, table and field probes without launching a solver.

```bash
export BASE="$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")"
export OUT="$PWD/runs/h-18961p8-phase" M="$PWD/runs/m01-r1"
source "$BASE/.venv/bin/activate"
export PYTHONPATH="$PWD:$PWD/src" OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1
export TMPDIR="$M/tmp" MPLCONFIGDIR="$M/mpl"
taskset -c 8-15 python -m examples.converter.m01 report --root "$M"
python -m pytest -q tests/app/test_m01_converter.py
python tools/engine_digest.py
```

The public fixture contains the three full differential matrices and current vectors.
The private archive is required to regenerate the switched evidence. The commands below
identify each stage independently. The runner requires its private `HOLD` path and
an active authorization for computation. The review hold blocks all three compute stages.

```bash
taskset -c 8-15 python -m examples.capability.phase_audit --archive "$PWD/runs/map1" --shift "$PWD/runs/shift-14708" --dest "$M/archive"
taskset -c 8-15 python -m examples.converter.m01 pilot --root "$M"
taskset -c 8-15 python -m examples.converter.m01 refine --root "$M"
taskset -c 8-15 python -m examples.converter.m01 field --root "$M"
```

Field checks took 36.52 s wall time with three workers and peak process RSS 559,252 KiB.
The 100 ns pilot wrote its trace in about 15 ms. Its failure file was indexed in place.
The 50 ns run took 0.106 s including polling. The [manifest](manifest.json) records
environment, provenance, initial build and fixture issues and resource limits.

## Local verification

160 distinct tests passed across the focused runs. The first combined check passed 139
and failed 12 SIL compilations because Zig could not write its shared cache. All 14 SIL
tests passed with a private cache. The nine new tests passed separately. Ruff and engine
digest passed. Engine revision stays at 1 because no map code changed. Full fast suite via CI.

```bash
export ZIG_GLOBAL_CACHE_DIR="$M/zig-cache" ZIG_LOCAL_CACHE_DIR="$M/zig-local"
taskset -c 8-15 python -m pytest -q -m "not slow" tests/app/test_{phase_audit,motor_capability,drive_joint,drive_coupled,block_a,m01_converter}.py tests/sil/test_sil_core.py tests/test_import_rules.py tests/app/test_app_layering.py tests/maps/test_engine_revision.py
```

## Proposed next decision

**M01-r2 only, if approved.** Test a local model anchored at zero and at selected
off-trajectory currents. Cap at 12 new static field points and 15 minutes. Reserve
independent held-out states and include all three failed probes. Stop at the first
nonpositive increment, >1 mWb·turn flux error or >250 W torque-equivalent error.

An alternative is to keep only the archived ideal-control screening results and pause.
Even success on a small set could miss errors elsewhere. Defer 30, 40, 60, 80 and
100 kHz comparisons until validated. A future SiC choice needs switching and conduction
losses, current ripple, junction temperature, controller latency and achievable shaft power.
