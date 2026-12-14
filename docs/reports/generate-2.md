# Magnetic design part B web: the four goals in the web app

Merged on merge, PR on open. Versions after the merge: `web/` 0.15.0 (srmcore 0.8.0, srmapp 0.22.0 and srmweb 0.15.0 unchanged).
Spec `docs/superpowers/specs/2026-12-07-generate-programme-design.md` section 7. Plan `docs/superpowers/plans/2026-12-13-magnetic-design.md` part B, items B6 and B7. Backend report `docs/reports/magnetic-goals-backend.md`.

## Goal

Show the stage-2 goals (weight, torque at base, power at top, ripple, all on coupled numbers) in the study pages, and let the owner start a magnetic-only study from the Generate form, as the owner's order (magnetic design before heat, 12 Dec) asks.

## What shipped

- Design card, design sheet and compare table: torque at base, power at top, ripple (coupled and uncoupled), coupling change, coupling passes, with notes for a carried coupling, uncoupled values, unsettled coupling and backfilled lines. Studies without goals look as before.
- Gallery plots: the goals as axes; the stacks of one cross-section (per ratio, cooling and seed) joined by a "Stack sweep" line in stack order.
- Generate form: a "Magnetic only" switch, on for the bike preset; it sends `rate: false` and the current-density cap (`settings.j_limit`) from a required field that starts empty. Turning it off drops the goals a magnetic-only base carried. The time estimate reads as a lower bound.
- Study page: the magnetic-only note and no winner; "Add goal values" starts a backfill for the lines the backend can fill, shows its state, cancels it, and reloads the designs when it ends.

## Results

| Check or measurement | Value | Where measured |
| --- | --- | --- |
| Frontend unit tests | 62 files, 461 tests, pass | cloud, `npx vitest run` |
| Type check and build | pass | cloud, `npm run build` |
| Old studies (no goal fields) | same card, sheet, compare and plot layout | unit tests |

## Decisions

- 2026-12-14, builder: the cap field has no default; the value is the owner's call, so Generate stays off until a positive cap is entered.
- 2026-12-14, builder: the backfill counts come from the lines, since no route serves the backfill job's own counts.

## Open after this step

- The cap value for magnetic-only studies (owner), then the first magnetic-only study over ratios 8, 12 and 15 (Tracker row "Generative magnetic design of the stator and rotor").
- A hard minimum on coupled torque at the required point (owner call).
- Part C optimiser and part D free-shape poles.

## Evidence

Independent review of the change found no wrong fields or units and eleven smaller issues (backfill offer and reload, an uncoupled-values note, family grouping, a self-comparing test, labels, cancel); all fixed before the pull request. CI on the pull request: see the PR.
