# Single-pulse search (low phase overlap)

Owner decision, 2026-12-15 20:49 WIB: "Search low-overlap designs". Background: `docs/coupling-results.md`, sections
"The collapse is cross-saturation" and "Phase overlap and single pulse". The three bike designs reach the required
torque only in continuous conduction, with every phase on at once, where real cross-saturation makes the joint
coupled stroke unusable. On single-pulse strokes the coupling settles (-2 to -5 %), but those designs reach only 34
to 51 % of the asked torque at base speed and 10 to 17 % at top speed. So the search has to look for designs that
meet the requirement with single pulses, and the coupled check stays the gate.

## Rule

`GoalSettings.single_pulse: bool = False`. When it is true, every stroke the search chooses for that study is a
single pulse (flux back to 1 % of its peak before the same phase turns on again; `envelope._simulate`'s test):

- the winding scan's feasibility and ranking use the single-pulse torque and power (`ScanPoint`),
- the chosen winding's envelope is the single-pulse envelope (`Evaluation.envelope`, the requirement ratios, the stack
  solve and the stack sweep read it),
- the uncoupled goal strokes (`drive.coupled.uncoupled_on_map`, through `min_copper_stroke`) are single pulses, so the
  coupled check starts from a single pulse.

The coupled passes themselves are not restricted: the joint model may move a phase into conduction past turn-on, and
an unsettled stroke already makes the stack infeasible (`Goals.reason`). That is the gate.

With `single_pulse` false nothing changes: every number stays as it is, and within one srmapp version the run hash is the one the study would have without the field (the version bump itself changes every run hash, as any release does).

## Overlap number (report only)

Each goal point reports `phases_on`: the mean over one rotor pole pitch of the number of phases whose current is above
10 % of the winding current limit, from the uncoupled stroke's phase currents (`UncoupledStroke.i0`). `Goals` gets
`phases_on_base` and `phases_on_top`; design lines and `DesignLineOut` carry them (None without goals). No limit uses
it.

## Steps

1. `srmapp.drive.envelope`: a keyword `continuous: bool = True` on `envelope`, `min_copper_stroke` and the private
   `_strokes` (False: return `_simulate`'s result and a zero start flux, no periodic pass). `fixed_stroke` unchanged.
   Tests: with `continuous=False` every chosen stroke has `psi_on == 0`; `envelope(..., continuous=False).torque`
   equals `torque_single_pulse` of the default envelope; default results bit-identical.
2. `srmapp.turns`: `choose_turns(..., continuous=True)`, `_envelope`, `_drive_key`/`_drive_summary`/the pool job carry
   it (the key must include it). With False the scan ratios are the single-pulse ones.
3. `srmapp.drive.coupled.uncoupled_on_map` and `coupled_on_map`: `continuous=True` passed to `min_copper_stroke`.
4. `srmapp.goals`: `GoalSettings.single_pulse` (pydantic `Field(False, repr=False)` so the repr, and with it the run
   hash of every existing goal study, is unchanged); `stack_goals` passes `continuous=not settings.single_pulse`;
   `phases_on_*` as above.
5. `srmapp.evaluate.evaluate_stage2`: with `goals.single_pulse` the scan, the stack solve's worst ratio, the stack
   sweep and every `_envelope` call use `continuous=False`. A rated evaluation (`thermal=True`) with single pulse is
   refused with a `ValueError` (the rating keeps continuous conduction; not needed for magnetic-only studies).
6. `srmapp.study`: `run_hash` appends `single_pulse=True` when it is set. `StudySpec` refuses `rate=True` with
   `goals.single_pulse`. `design_line` writes `phases_on_base`/`_top` and `single_pulse`.
7. srmweb: `DesignLineOut` fields, schema dump and `web/src/api/schema.ts` regenerated; the bike preset sets
   `goals.single_pulse` true. The Generate form: a "Single pulse only" switch beside "Magnetic only" (on for the bike
   preset), sent as `goals.single_pulse`. `examples/bike_search.json` and `bike_search_smoke.json` set it.
8. Docs: `docs/coupling-results.md` short section pointing here; `docs/bike-search.md` one paragraph; CLAUDE.md
   srmapp paragraph; srmapp 0.24.0, srmweb and `web/` 0.16.0.

## Checks before merge

- Fast suite and web unit tests green; new tests for steps 1, 2, 4 and 6.
- On the LattePanda, from a worktree of the branch: a small magnetic-only bike study (ratio 15, a few candidates) with
  `single_pulse` on: at least the scan and goals run without error; report how many stacks meet the requirement and
  whether their coupled strokes settle.
