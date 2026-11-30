# Bike v1: loss-only search and winner export

Merged 2026-11-30, PR #51. Versions after the merge: srmapp 0.15.0, srmweb 0.12.4 (srmcore 0.8.0 and `web/` 0.12.0 unchanged).
Plan `docs/superpowers/plans/2026-11-30-loss-only-search.md`. Detailed results `docs/bike-v1-gates-results.md` (section "Loss-only search"). Guide `docs/bike-search.md`.

## Goal

Search for the lightest bike motor without a thermal rating for every design (about 1 h each), and rate only the best few. Write the best designs as setup files that open in the web app.

## What shipped

- `thermal.loss_proxy`: copper, iron (with the rated iron factor) and mechanical loss per kg at the required continuous shaft torque, from the base speed up.
- `evaluate_stage2(loss_only=True)` and `SearchSettings.loss_only`: designs are ranked by EM peak kW/kg; the loss only breaks ties.
- `bike_search`: `loss_only` and `finalists` in the spec. After each ratio the top finalists are rated through the web Evaluate path. The winner rule runs over the rated finalists. The report lists the finalists.
- Setup files: `srmapp.case.setup_document`, `OUT_DIR/setups/*.srm-setup.json`, and the `export` command.
- srmweb 0.12.4 serves the new evaluation fields.

## Results

| Check or measurement | Value | Where measured |
| --- | --- | --- |
| Loss-only design time | median 768 s, range 578 to 1115 s (6 designs) | LattePanda, smoke spec |
| Rated finalist time | 10 889 s (3.0 h) at a 24 GB memory peak (earlier estimate: 1 h) | same |
| Smoke search, whole run | 4 h 21 min, 6 of 30 sampled designs evaluated, 1 feasible | same |
| Finalist, EM peak / loss / rated | 1.58 kW/kg (1.51 on the design line) / 95 W/kg / 0.26 continuous and 1.10 peak kW/kg | same |
| Winner | none: the rated check found no stroke at the peak torque at 6630 rpm | same |
| Tests | 637 fast app and web-setup tests pass; 2 slow thermal tests pass; CI green (9 jobs) | LattePanda, CI |

Against the 10 to 15 % target: none of these numbers meets it yet. The loss is a ranking aid (about ±30 % on its iron share), not a temperature. The EM peak sat 44 % above the rated peak for the one finalist (1.01 above the nominal peak), so only a rated finalist carries numbers the target applies to.

## Decisions

- 2026-11-30, builder: rank by EM peak kW/kg; the loss never removes a design.
- 2026-11-30, builder: rate the finalists through `evaluate_design`, so the exported file and the rated line agree.
- 2026-11-30, controller: the smoke spec samples 30 candidates (12 gave no feasible design).
- 2026-11-30, controller: the proxy uses the winding the rating tries first (`_torque_first`); the smoke run was made before this change and was not repeated (3 h per rating).
- 2026-11-30, controller: srmweb 0.12.4 added the fields, because the response model must carry every engine field.

## Open after this step

- Proxy has no measured link to the hot spot (tracker).
- A finalist rating takes about 3 h and 24 GB; the owner's out-of-memory policy is open.
- Mutual coupling and the full search (6 ratios) are still to do.
- The smoke run did not exercise a feasible finalist; a feasible rated winner is untested on real data.

## Evidence

CI run on PR #51: 9 jobs pass (after one fix, the response-model field check). Reviews: per-task reviews of Tasks 1 to 7, a final whole-branch review, one fix wave and a scoped re-review. Smoke run data: `runs/bike-smoke-loss2/search.jsonl` (not committed).
