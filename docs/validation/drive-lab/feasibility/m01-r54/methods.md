# Reproducing the M01-r54 decision

## Frozen inputs

Use [registration a35318a](https://github.com/yusnimawl/srm-forge/tree/a35318a2930566ac10b99033b643241f28a1646f/examples/converter/r54), the [r48 plan](../../../../../examples/converter/r48/plan.json) and the [original winding](../m01/manifest.json).
H-7.0 uses 59 turns and two parallel paths at 0.0864101 Ω phase resistance.
Only the registered compare_clamp alternative was coupled. The supervisor runs at 20 kHz. The gate events use encoder position and instantaneous modeled current, without PI.
Use 4,096 counts per mechanical revolution, half-count compensation and 600/200 ns rise/fall compensation. Trip at 125.29 A and release 1 A lower.

## Execution record

The runner used the isolated Linux worktree with CVXOPT 1.3.3, single-threaded BLAS and the existing private case paths.
The executed command was `taskset -c 8-15 python -m examples.converter.r54.pilot`.
The parent reserved 3,600 s, locked prior workers, monitored service, heat, memory and pause guards and charged actual elapsed time.
The completed receipt prevents a second dispatch. No new run is authorized.

## Checks before use

On each block, locate encoder gate boundaries on the 50 ns clock. Solve direct fields at most 10 µs apart to place the local coenergy model.
The initial interval through 600 ns is unexcited. Each later cell has a frozen displaced midpoint and a separate static solution with the same mesh and material.
The r52 accelerated kernel retains fresh numerical factorizations. Placement cost 664.6 s and independent checks 606.6 s, with 56.2 s left for setup, replay and overhead.
The checks share the 2D field formulation. External reference gaps were 15% for aligned inductance and peak linkage and 19.2% for peak torque against a 10–15% target.

## Replay

Integrate the four-phase flux equations with active-set diode complementarity, trapezoidal winding drop and full tangent matrices.
Each grid advances its own currents, restores the uninterrupted bridge clock and verifies every gate against the r53 C replay and independent edge timing.
The 200 ns grid was previously rejected. No clamp event occurred here. Switch and diode RMS include zero-current intervals.
Sampled plot points are for display. Full-grid integration uses [r48 windows](../../../../../examples/converter/r48/windows.py) and accounts for stored magnetic energy.

## Interpretation of controls

The voltage integral uses candidate bridge levels +293, −2 and −297 V. An open phase can block the reverse rail. Do not treat commanded voltage as linkage.
Use linear interpolation at the original 17.5° and 48.1667° mechanical crossings for the linkage table. Signed and absolute deficits are separate.
The screen uses recorded pilot currents unchanged. The no-trip row is a diagnostic only. Changes to excitation would change the currents in a new coupled solve.
Three pitches span exactly 2,048 encoder counts. No single-pitch periodicity was imposed.

## Public checks from the worktree root

```bash
python -m pytest -q tests/app/test_m01_compare_r54.py tests/app/test_m01_results_r54.py
MPLBACKEND=Agg python -m examples.converter.r54_plot
```

The plot regenerates from public tables. No solver, device or private cache is required.
For local reconstruction with the original read-only traces, case ledger and baseline, use `python -m examples.converter.r54_report` then `python -m examples.converter.r54_screen`.
The identity probe uses only HELLO. Its archived output includes SHA-256 values for preserved local recovery files. No binary or raw solver cache is published.
