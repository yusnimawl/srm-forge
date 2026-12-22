# How to reproduce the 5,304 r/min comparison

Read the [results and review point](summary.md) first.
Use the [frozen inputs](manifest.json) from the [retuned comparison](../refinement.md).
The [proposal](run-list.csv) lists later points too. This driver accepts only Block A.
Neither the 12% reserve in the earlier screen nor its automatically selected firing
angles count toward the shaft requirement.

## What stays fixed

Both 8/6 sections use an 85.222 mm stack, alternating polarity, 59 turns per pole,
two parallel paths, 50% fill and aluminium at 120 °C. Each path has 3.269 mm².
The 20-turn field reference takes phase current times 59 / 40. The maps, material
files and both reconstructed designs must match their pinned hashes.

## Which controls are compared

- Use the same 80 by 80 independent-phase firing search on both full maps at 300 and 355 V. Repeat at 90% of the winding ceiling to estimate sensitivity.
- Settle the selected controls with four coupled phases on 52 field positions. Apply no fictitious torque allowance. Keep each attempt even if it misses.
- Round the lower supported shaft estimate down to a common 250 W step. Check the next step at the original controls. This bounds the demonstrated strokes only.
- [Propose nearby controls](../../../../examples/drive_lab/match.py) with a 5 by 5 timing grid spaced by 1/6° around each pulse. Solve for current between 97% and 100% of its cap where possible.
- Choose a low predicted winding loss as the seed. Recompute the field, regional losses and dense drive for each selected pulse. Among accepted matches choose the lowest modeled total loss.

## How the matched pulses were chosen

For 355 V, center the estimate using each design's 300 V prediction error.
The midpoint of the three-estimate range came in 10.27 W below the intended
center for Open slot and 11.56 W below it for Field cut. Add that bias to the
predicted change at the selected timing before re-solving. Use the [final controls](controls.json) for replay.

## Which checks count

The outer solve requests a 0.1% current change, with at most eight passes.
Require full coupling, less than 0.5% relative RMS current change and less than
1% peak-normalized flux residual. Integrate the final local flux model on both
360 and 720 steps. Reject nonperiodic operation, rail errors and clipped tails.

Use all four phase traces to check the 170 A device peak including the existing
420 V, 20 kHz ripple rule. Check phase RMS against 20 A/mm². Continuous conduction
is allowed. Reconstruct voltage using the step's starting current and actual
terminal flux. The endpoint-average reconstruction is a diagnostic only.

## How to read the power balance

Converted watts equal field mean torque times angular speed. Cross-check against
two flux-loop integrals from the same field linearization. Subtract iron and drag
once from each estimate. Add DC winding loss to converted power for modeled input.
Report the [torque profile](../../../reviews/2026-12-22-torque-profile.md) separately.

## Meeting a request and matching output

Each valid stroke meets the request when all three shaft estimates reach it.
A spread over 50 W or estimates on both sides of the request leave it unresolved.
For example, 30,120 W and 30,300 W both clear 30 kW, but they differ by 180 W.

Shapes shows comparative losses only when all estimates for both machines fall in
the same inclusive window from the selected target to 50 W above it, with at most
50 W between field outputs. A pair at 30,120 and 30,121 W would need a different
comparison target too. This numerical check does not resolve physical uncertainty.

Shapes uses the full-current strokes to decide the 30 kW gate. It independently
chooses the lowest modeled loss per design inside the comparison window.
If the common target is 30 kW, the full-current request and the loss match
have separate controls in the viewer. A tuned stroke cannot replace a gate stroke.

## What the voltage check found

For Open slot at 355 V and 360 steps, substituting the first flux for the final
flux adds 0.00254 V of apparent rail error. The actual last step respects the rail.
Averaging step currents instead of using the explicit update produces an apparent
355.47 V maximum. The audit keeps both values and checks the polarity of every rail step.

## Audit an existing run

From the repository root, activate the [Linux environment](../../../../README.md#development).
The two original HDF5 maps and raw attempt directories stay on the runner.
The audit stages both derived files, then replaces changed files one at a time.
Retrying repairs missing or incomplete `dense.npz` and `audit.json` without a field solve.
The request, field and loss records remain unchanged. Use a disposable copy of the
run to preserve earlier derived files too. Choose a new path for the aggregate report.

```bash
work=runs/drive-lab/block-a-aa93e75
maps=runs/refine-drive/cache
python -m examples.drive_lab.run_block_a "$work" "$maps" --audit "$work/recheck.json"
```

## Replay only on an approved, idle Linux runner

Use a fresh directory and set SENSOR to the CPU package temperature file in millidegrees Celsius.
Review the controls first. The solver monitors the local SRM Web queue, temperature,
60 GB free space and a pause file in the working directory. The run stops at ten attempts
or 9,000 seconds from the screen file timestamp. Each row consumes a separate attempt.

```bash
evidence=docs/validation/drive-lab/block-a
work=runs/drive-lab/block-a-replay
maps=runs/refine-drive/cache
python -m examples.drive_lab.run_block_a "$work" "$maps" --screen
python -m examples.drive_lab.run_block_a "$work" "$maps" --solve "$evidence/controls.json" --sensor "$SENSOR"
```

## Show the results in Shapes

The following command updates a finished local snapshot in place. It adds only complete
pairs. The original stack sweep, its solved count and the 355 V drive comparison stay unchanged.
A diagnostic with a reduced current ceiling cannot displace the full-current attempt.

```bash
python -m examples.drive_lab.gate_view runs/shape-lab/current.json docs/validation/drive-lab/block-a/results.json
```
