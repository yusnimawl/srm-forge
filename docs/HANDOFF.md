# Handoff guide: srm-forge

Written 2026-12-15 for a cold start; updated until 2026-12-21. Source of truth: `origin/main` (last code merge PR #74, 2026-12-19, a647248). Owner, 2026-12-17: the magnetic design work is handed off; its summary up to study G is `docs/reports/magnetic-design-studies.md`. The work went on until 2026-12-19 (studies H and two full-accuracy batches, Section 6.1). Owner, 2026-12-19: the heat rating was cancelled and the handover is the focus; no run is going on.

If you start here, read Section 6.0 first.

How to read this page. Each fact names its file. "Inferred" marks a statement that no file states directly. `CLAUDE.md` is the long, exact record of the current state. This page is the short way in.

## 1. What this is

srm-forge is an in-house design tool for radial switched reluctance motors (SRM). It has five parts:

- `srmcore`: the engine. Geometry, mesh, nonlinear 2D magnetostatics (NGSolve, with scikit-fem as a cross-check), flux-linkage and torque maps, losses, thermal solver, rotor stress.
- `srmapp`: the requirements-driven search. Candidate generator, winding scan, drive model, ratings, hard limits, studies.
- `srmweb` and `web/`: a FastAPI server and a React app. Cases, studies (the Generate page), analysis tabs.
- `srmsil` and `hil/`: control software-in-the-loop and a two-board hardware-in-the-loop rig.

Goal order (owner rule, `CLAUDE.md` "Owner-facing text"):

1. A bike motor: planetary gear, motor up to 20 000 r/min, highest power density, prototype stacks and wound stator from the stack supplier (jystator).
2. A car motor.
3. Pitching the tool.

## 2. Where things stand on 2026-12-19

### Versions on main

| Package | Version | File |
|---|---|---|
| srmcore | 0.8.0 | `pyproject.toml`, `src/srmcore/__init__.py` |
| srmapp | 0.27.1 | `src/srmapp/__init__.py` |
| srmweb | 0.16.0 | `src/srmweb/__init__.py` |
| `web/` | 0.16.0 | `web/package.json` |
| srmsil | 0.9.1 | `src/srmsil/__init__.py` |

Only srmcore carries the validation label (Section 3).

### Done

- Engine milestones M1 to M5: geometry, mesh, solvers, maps, validation. Report `docs/validation-report.md`, verdict PASS.
- Roadmap steps R1 to R5, R6d, R8a and R8b. One report each in `docs/reports/`, listed in `docs/reports/README.md`.
- Bike motor v1 work: hard limits, continuous conduction, loss-only search, stack solve, iron factor, statistical (root-sum-square) rated stack, boost output, bearing and gap checks. Results in `docs/bike-v1-gates-results.md`.
- Generate stage 1 (studies in the web app, PR #58) and stage 2 (four goals, stack sweep, magnetic-only studies, PRs #65 and #66).
- Coupled stroke (phase-to-phase mutual flux, PR #64) and the coupling check fix (PR #67). Report `docs/reports/coupled-stroke.md`.
- Joint coupled stroke (PR #68), single-pulse search (PR #69) and the bending-limited stack (PR #70), described under Open below because their results leave work open.
- Seven single-pulse studies with aluminium coils (A to G, 2026-12-16 to 2026-12-17): none meets the requirement. Summary `docs/reports/magnetic-design-studies.md`, numbers `docs/coupling-results.md`.
- Coupling continuation, PR #71 (srmapp 0.26.0, 2026-12-18): the coupled check steps the coupling strength down after a failed pass and climbs back to full, so overlap strokes now settle. Report `docs/reports/coupling-continuation.md`.
- Coil polarity, PRs #72 and #73 (srmapp 0.27.0, 2026-12-18): `coil_polarity` "grouped" (default) or "alternating", as a design, search and study setting. Report `docs/reports/coil-polarity.md`, results `docs/validation/coupling/polarity/summary.md`.
- Study H (2026-12-18 to 2026-12-19): study F's spec with alternating poles and phase overlap. 43 stacks reach 1.12 at both goal points with coupling counted, on the screening mesh. Summary `docs/validation/coupling/study-h/summary.md`.
- Full-accuracy coupled checks of study H designs (2026-12-19), two batches. Five designs pass 1.12 at both points; the lightest is 33c2faff1cb9-s0 (8/6, 9.04 kg). `docs/validation/coupling/full-accuracy/summary.md` and `full-accuracy-2/summary.md`.
- Study setup limits, PR #74 (srmapp 0.27.1, 2026-12-19): setup files, Make case and finalist ratings now carry the study's `j_limit` and the other limits. Report `docs/reports/study-setup-limits.md`.

### Open

- **Pull request #68, merged 2026-12-15 (433cdc0).** "Joint coupled stroke: re-run all phases together". It replaces the phase-by-phase coupled re-run with a joint solve of all phase voltage equations (srmapp 0.23.0). New files: `src/srmapp/drive/joint.py`, `tests/app/test_drive_joint.py`, `examples/coupling_diag.py`. `srmcore.maps.stroke.stroke_values` gains the incremental inductance matrix on request, and the engine digest pin changes. CI passed (9 jobs). The slow-marked tests passed on main 0fd244e just before (265 passed, 5 h 39 min). On the three bike designs it does not settle yet: the joint stroke is invalid on pass 1, so the result stays the first all-phase solve (`docs/coupling-results.md`, "Results after PR #68"). Plan: `docs/superpowers/plans/2026-12-15-joint-coupled-stroke.md`.
- Why #68 exists: on the three bike designs the present coupled re-run finds no stroke. With all four phases on, the iron cross-saturates, and the mutual flux is 67 to 149 % of a phase's peak flux. Holding the drive model's currents would need 2.6 to 12.9 kV against the 300 V bus (`docs/coupling-results.md`, "Diagnostic: why the re-run finds no stroke").
- **Single-pulse (low-overlap) search, pull request #69, merged 2026-12-16 (7a2ac1d).** Owner decision 2026-12-15: search low-overlap designs, because the bike designs reach their torque only with every phase on, where real cross-saturation makes the coupled model unusable. With `goals.single_pulse` every stroke the search chooses is a single pulse and the coupled check stays the gate (srmapp 0.24.0, srmweb and `web/` 0.16.0; plan `docs/superpowers/plans/2026-12-15-single-pulse-search.md`). Report `docs/reports/single-pulse-search.md`. A probe of 35 cached designs and a first 8-candidate single-pulse study found no design that meets the requirement on single pulses (best 0.96 and 0.79 of it; `docs/coupling-results.md`, "Single-pulse search: probe and first study").
- **Bending-limited stack, pull request #70, merged 2026-12-16 (cb5d548).** The stack solve and the stage-2 stack sweep stop at the longest stack that passes the bending check (srmapp 0.25.0). Report `docs/reports/bending-stack-top.md`.
- A design that meets the bike requirement with phase coupling counted (Section 6.1), then the optimiser, free-shape poles, critical speed model, slot oil cooling and full-accuracy finalists. Order and "done when" in Section 6.
- Owner calls still open (`docs/reports/magnetic-goals-backend.md`): a hard minimum on coupled torque at the required point.
- The whole test suite (fast and slow) passed on the LattePanda on 2026-12-17 on main 548f673 (code as of PR #70): 2767 passed, 0 failed, 1 skipped (`tests/app/test_drive_continuous.py:72`, the test's own "no periodic stroke at this speed" skip), in 7 h 51 min. Log `runs/tests/slow-2026-12-17.log` and summary `runs/tests/slow-2026-12-17-summary.md` on the runner. A first try failed on a full `/tmp` (a 16 GB in-memory disk; pytest keeps three runs' scratch, about 7 GB each), so run the full suite with `TMPDIR` on the home disk. The 2026-12-15 run on 0fd244e was the slow-marked tests only (`-m slow`, 265 passed, 5 h 39 min).
- An information request went to jystator on 2026-12-11 (materials including Fe-Co Hiperco 50, prices, an EDM sample, lead time, data sheets, rotor rib width). No reply is recorded yet.

### Results so far (bike motor)

| Result | Value | Source |
|---|---|---|
| Old winner, ratio 15 (design 22cb25162f06) | 8/6, 196.9 mm OD, 96.4 mm stack, 16.05 kg, EM peak 2.08 kW/kg, rated peak 1.87 kW/kg, rated continuous 1.00 kW/kg | `docs/bike-v1-gates-results.md`, "Full bike search" |
| Ratio 8 | no feasible design inside the 200 x 180 mm box | same |
| Check study 7843623a (boost) | no finalist passes the rated set, boost 9 to 23 kW against 40 kW | same, "Check study 7843623a" |
| Levers study 9a59d7ec (aluminium coils, base at half top speed, spray shaft) | finalists about 9 kg, nominal peak 2.8 to 3.6 kW/kg, all fail the heat or torque check | same, "Levers study 9a59d7ec" |
| Single-pulse probe (35 cached ratio-15 designs) and first single-pulse study (8 candidates) | none meets the requirement; best 0.96 (aluminium, base at half top speed) and 0.79 | `docs/coupling-results.md`, "Single-pulse search: probe and first study" |
| Single-pulse studies A to G (aluminium, ratios 15 and 12, 3 seeds from D on) | none meets the requirement; best before coupling 1.109 at 170 A and 20 A/mm² (8/6, 8.4 kg, study F, 355 V bus); 1.121 to 1.128 only with the caps lifted (G, a test), and those lose 12 to 15 % at base to coupling; power at top speed binds | `docs/reports/magnetic-design-studies.md` |
| Study H (alternating poles, phase overlap, 12 coupled passes, screening) | 43 stacks reach 1.12 at both points with coupling counted; best 1.31 to 1.68 | `docs/validation/coupling/study-h/summary.md` |
| Full accuracy, batch 1 | only 33c2faff1cb9-s4 (8/6, 17.2 kg) passes, 1.731 at base, 1.895 at top; the three lightest (8.1 to 8.5 kg) fall below 1.12 at base | `docs/validation/coupling/full-accuracy/summary.md` |
| Full accuracy, batch 2 | all four pass: 33c2faff1cb9-s0 (8/6, 9.04 kg, 78.1 mm stack) 1.163 / 1.440; 455f815f7702-s2 (8/6, 10.04 kg) 1.219 / 1.608; a2a6697625b4-s1 (6/4, 10.59 kg) 1.334 / 1.440; f9543fb7ac10-s1 (6/4, 10.63 kg) 1.256 / 1.376 (base / top, against 1.12) | `docs/validation/coupling/full-accuracy-2/summary.md` |
| Heat rating of 33c2faff1cb9-s0 | not done: cancelled by the owner on 2026-12-19 after 75 stroke solves, no result | Section 6.1 |
| Realistic target | about 2.5 kW/kg rated peak on silicon steel | `docs/research/srm-power-density-levers.md` |

## 3. What is verified and what is not

### Validation label

srmcore 0.8.0 is "2D-verified". `VALIDATED_VERSIONS` is ("0.4.0", "0.7.0", "0.8.0") in `src/srmcore/maps/validation.py`. The label covers the 2D EM map engine only. It does not cover srmapp, the drive model, losses, thermal ratings or the web layer. Evidence: `docs/validation-report.md` (mesh convergence, TEAM 24, FEMM, Krishnan 6/4, EMDLAB and Maxwell, speed budgets, CI on tag v0.8.0).

### Accuracy against the owner's 10 to 15 % target

| Quantity | Error against measured motors | State |
|---|---|---|
| La and psi_max | 15 % | at the top of the target |
| Peak torque | 19.2 % | above the target |
| Thermal rating | a band (nominal, rated, worst case) | no prototype measured yet |

Source: `MEASURED_GAP` in `maps/validation.py`, described in `CLAUDE.md` "Map products" item 9. Comparisons between close designs are more reliable than absolute values (`docs/superpowers/specs/2026-12-07-generate-programme-design.md` section 4). No source measures how much more.

### Known gaps

EM and drive:
- Phase coupling. The maps hold one excited phase; the coupled stroke adds the mutual flux in FE. Since PR #71 overlap strokes settle (6 to 9 passes). With grouped poles coupling costs 36 to 52 % of the torque on study F's designs; alternating poles cut that, and the five full-accuracy passes lose between +4 % and -23 % (`docs/validation/coupling/full-accuracy-2/summary.md`). The coupled check is an FE stroke, not a measured one; no prototype has checked it.
- Coil polarity and iron loss. Alternating poles are chosen for torque only. Their iron loss is not computed. A hand sketch from the pole pattern (not FE; overlap and rotor flux ignored) gives 20 back-iron flux reversals per electrical cycle with alternating against 12 with grouped, so more back-iron loss is likely (`docs/validation/coupling/polarity/img/flux_direction_steps.png`). Also open: at a fixed equal current on phases A and B, grouped gives more torque than alternating (43.1 against 29.1 N·m), the opposite of the coupled stroke (`docs/validation/coupling/polarity/summary.md`, "Figures").
- All phases use phase A's firing angles. Mutual end-winding inductance is not modelled (`docs/reports/coupled-stroke.md`).
- 3D end effects. R4 gate G1 failed, so no correction exists. The measured gap sits in the budget rows `end_effect` and `measured_lu` (`docs/r4-end-effect-results.md`).

Losses and heat:
- Iron loss. The model reads 18 to 78 % below Materu's measurement. Kiyota's measured iron-and-other loss is about 3x the model below 1.5 kHz (`docs/r3-loss-results.md`). The rated set covers this with an iron factor. For continuous conduction the factor is 5.3, and the part below 1740 Hz is unmeasured.
- Skin and proximity copper loss is computed in wire mode only. Density mode adds a note (`CLAUDE.md`, Thermal item 7).
- Gate V3 (winding conductivity) is not reproduced exactly: Milton is 10.6 % off at fill 0.47 (`docs/r5-thermal-results.md`).
- Spray-only coolings have no stator cooling path, so their continuous ratings read low (`docs/bike-v1-gates-results.md`).
- Slot oil cooling is not modelled. No cited h for oil in a slot channel was found, and the slot option takes water-glycol only (`docs/r5-sources.md` item 6g).
- Assumed material data (grade C): 10JNEX900 expansion 12e-6 1/K, iron specific heat 438 J/(kg K) carried over from Faiz 2009. Resin has zero heat capacity.
- The boost bus voltage of 355 V is an estimate (`docs/bike-search.md`, "Boost").

Mechanics:
- Critical speed uses Dunkerley with rigid supports, which errs on the unsafe side. The span allowance of 15 mm is a placeholder (`docs/r5-sources.md` section 10).
- Side pull (unbalanced magnetic pull) is not modelled. Research stopped part way: `docs/research/srm-side-pull-and-critical-speed.md`.
- The NSK bearing speed result is provisional. No NSK set factor was found (`CLAUDE.md`, srmapp paragraph).
- The analytic rotor stress model is valid only inside its FE-derived box. Imported iron reads `not_run`. Rotor tip growth reads up to about 9 % low (`CLAUDE.md`, "Thermal and rotor stress" item 3).
- Rotor fatigue: 10JNEX900 has no fatigue data. Parked until the prototype (core spec §10).

Platform:
- CI runs on Linux only. Windows is not tested (`CLAUDE.md`, Commands).
- The full-model 3D TEAM 24 test needs about 14 GB and runs on the runner only.

## 4. How to set up and run

Commands below come from `README.md`, `CLAUDE.md` and `docs/bike-search.md`. CLAUDE.md writes them in PowerShell form. The Linux form is the same with `source .venv/bin/activate`.

### Install (Linux, Python 3.12 or newer)

```bash
sudo apt install libglu1-mesa libxcursor1 libxft2 libxinerama1
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev,ngsolve,web,hil]"
cd web && npm ci && npm run build && cd ..
```

The runner setup list is in `docs/remote-setup.md`, section "LattePanda".

### Tests

```bash
python -m pytest -m "not slow"                       # fast suite (what CI runs)
python -m pytest                                     # include slow property/quality tests
python -m pytest tests/mesh/test_band.py::test_name  # single test
cd web && npx vitest run                             # frontend unit tests
```

The fast suite must stay under 30 min on CI. CI runs it in four parts on Python 3.12 and 3.14 (`.github/workflows/ci.yml`). The slow suite runs on version tags, weekly and on manual dispatch (`.github/workflows/slow.yml`).

### Web app

```bash
srmweb          # http://127.0.0.1:8000
```

`SRMWEB_WORKERS` must be at least 2. A non-loopback host needs `SRMWEB_TOKEN`. HIL and custom controllers refuse a non-loopback host. Other variables: `SRMWEB_DB`, `SRMWEB_CACHE_DIR`, `SRMWEB_STUDY_DIR`, `SRMWEB_STUDY_CACHE` (`CLAUDE.md`, "Web layer"). After an API change:

```bash
python -m srmweb.openapi web/openapi.json; cd web; npm run gen:api
```

### A magnetic-only study

A magnetic-only study runs no thermal rating. The current-density cap stands in for heat.

1. Open the Generate page and choose the bike preset.
2. Leave "Magnetic only" on. Enter the cap: 20 A/mm² (the form field is in A/mm²).
3. Set ratios 8, 12 and 15. Press Generate.

The form sends `rate: false` and `settings.j_limit` = 2.0e7 A/m² (`docs/reports/generate-2.md`). The same body can go to `POST /api/studies` as a `StudySpec` (`src/srmapp/study.py`). A spec with `rate` false and no `settings.j_limit` is refused.

Inferred from `src/srmapp/bike_search.py`: the CLI `run` command reads a `BikeSpec`, which has no `rate` field. So the CLI cannot start a magnetic-only study on main. Use the Generate page.

### Bike search CLI (a client of the running web app)

```bash
.venv/bin/python -m srmapp.bike_search run examples/bike_search_smoke.json [--name NAME]   # start a study and follow it
.venv/bin/python -m srmapp.bike_search report STUDY_ID                    # winner per ratio and cooling
.venv/bin/python -m srmapp.bike_search export STUDY_ID OUT_DIR            # finalists and winners as setup files
.venv/bin/python -m srmapp.bike_search import PATH [NAME] [--spec SPEC]   # import a finished bike search folder
python -m srmapp.bike_search backfill STUDY_ID        # add the stage-2 goal fields to a study's old lines from the cached maps
```

The token comes from `~/.srmweb_token`. Spec files: `examples/bike_search.json` and `examples/bike_search_smoke.json`. Guide: `docs/bike-search.md`.

### Coupling check

```bash
python examples/coupling_check.py SETUP.srm-setup.json [--cache-dir DIR] [--workers N] [--uncoupled-fe] [--json PATH]
```

It compares the coupled and uncoupled stroke at base speed (peak torque) and top speed (peak power). On the runner it ran one design at a time in a `systemd-run --user --scope` with MemoryHigh 20G, MemoryMax 24G, MemorySwapMax 4G, `--workers 8` and its own cache `cache-coupling` (`docs/coupling-results.md`).

### Validation report

```bash
python tools/validation_report.py      # writes docs/validation-report.md, exit 1 on FAIL
python tools/engine_digest.py --update # after a change to engine code that decides map numbers
```

If an engine change can alter map numbers, bump `ENGINE_REVISION` in `src/srmcore/maps/dataset.py` before the digest update (`CLAUDE.md`, "Map pipeline" item 3).

## 5. The runner machine and how work was split

The runner is a Linux mini PC (LattePanda, i5-1340P, 16 logical CPUs). It:

- runs the web app `srm-web` as a systemd service. Memory limits: `MemoryHigh=20G`, `MemoryMax=24G`, `MemorySwapMax=4G`, `OOMPolicy=stop` (`docs/bike-search.md`).
- runs long studies, FE runs and the slow test suite.
- pulls merged main only when no study runs, then restarts `srm-web`.

Studies run inside `srm-web`. One OOM kill stops the whole web app, studies included. A study needs its own cache directory, not under /tmp. A study stops when the cache disk has less than 60 GB free (`docs/bike-search.md`, "Strokes and disk"). Run outputs such as `runs/` and `studies/` stay on the runner and are git-ignored.

How the work was split:

1. Design and code on a development machine (a laptop or a cloud session), on a branch.
2. Open a pull request. CI runs the fast suite.
3. The owner merges.
4. The runner pulls main when idle and runs the long jobs. Results come back as commits to `docs/` (for example `docs/coupling-results.md`, `docs/validation/coupling/*.json`).

`docs/remote-setup.md` describes the three machines and the SSH tunnel for the web UI.

Runner session. From 2026-12-11 the runner was driven by a Claude Code session on the LattePanda ("working session"). It was lost in a network outage on 2026-12-19 (09:38 to 11:39 WIB) and could not reattach. Since then the owner's session "Hey" on the same machine and folder is the runner. A new contributor needs only a shell on the runner (or the web app through the tunnel); no session is required.

State on the runner at handover (2026-12-19): no job runs. The heat-rating case of 33c2faff1cb9-s0 (web case 93741144, full preset, jacket cooling, `j_limit` 2.0e7) is a stale draft in the web app; the 75 stroke solves it finished stay in the web cache, so Evaluate on that case reuses them. The web server still runs srmapp 0.27.0: pull main (0.27.1) and restart `srm-web` before the next run. The pytest scratch of the 2026-12-17 full suite (about 20 GB under `runs/tests/`) can be deleted.

Records. The repository is the primary record. The Notion pages mirror it: the project history "SRM design tool — how it was built", the tracker "srm-forge progress" and the wiki "srm-forge wiki". Their links are in `CLAUDE.md`. CLAUDE.md asks every session that changes the project to update them.

## 6. Next steps in order

### 6.0 Where to pick up (2026-12-19)

1. Iron loss of both coil polarities on 33c2faff1cb9-s0 (owner question, not yet run). Light: the Losses tab or `srmapp.losses.efficiency_map` on a case with `coil_polarity` grouped and one with alternating. Decides whether alternating poles stay.
2. Heat rating of 33c2faff1cb9-s0 (cancelled 2026-12-19). Pull main first, then Evaluate case 93741144 in the web app (web estimate about 6.4 h at `full`, not measured). Record it in `docs/validation/coupling/heat-rating/summary.md`. Then rate the next designs of the batch-2 table if it fails.
3. Why the fixed-current snapshot favours grouped poles while the coupled stroke favours alternating (Section 3, Known gaps). A back-iron flux plot during overlap at the stroke's own currents would settle it.
4. The order gate (6.7): steps 2 to 4 are still open. Accuracy stays 15 % (La, psi_max) and 19.2 % (peak torque) off measured motors, above the 10 to 15 % target, so 33c2faff1cb9-s0's 1.163 at base leaves little margin.

### 6.1 Find a design that meets the bike requirement with coupling counted

Status 2026-12-19 (handover): met at full accuracy by five designs (table in Section 2). The heat rating of the lightest, 33c2faff1cb9-s0, was started on the LattePanda and cancelled by the owner after 75 stroke solves; it has no result (Section 6.0, item 2). The status below is kept as written.

Status 2026-12-19 (afternoon): met at full accuracy by five designs; the lightest is 33c2faff1cb9-s0 (8/6, 9.04 kg) at 1.163 / 1.440 (`docs/validation/coupling/full-accuracy-2/summary.md`), and its heat rating (full mesh, jacket) runs on the LattePanda; record it in `docs/validation/coupling/heat-rating/summary.md`. Earlier the same day: met at screening and, for one design, at full accuracy. Study H (alternating coil polarity, phase overlap, srmapp 0.27.0) found 43 stacks at 1.12 or more at both points with coupling counted; at full accuracy 33c2faff1cb9-s4 (8/6, 17.2 kg) passes at 1.73 / 1.90, and the three lightest stacks fall just under 1.12 at base (`docs/coupling-results.md`, "Study H"). Next: full accuracy on the lightest stacks above 1.12, then a heat rating; set the study `margin` to 1.12 if the gate should be 1.12. The history below is kept as written.

Status 2026-12-17: no single-pulse design meets it. Studies A to G (owner picks, 2026-12-16) ruled out the length limit, bending, the top speed (ratio 12 against 15), the bus voltage (355 V against 300 V) and the current caps (250 A and 30 A/mm² against 170 A and 20 A/mm²). Power at top speed stops near 1.10 to 1.11 of the requirement against 1.12 needed. The runner's reading (not tested by a separate run): at top speed a single pulse is too short for the bus voltage to build more flux. Summary `docs/reports/magnetic-design-studies.md`; numbers `docs/coupling-results.md`.

Next lever: allow phase overlap (continuous conduction) at the top-speed point only, and keep single pulses at base speed, where the iron cross-saturates most. Steps:

1. First check, no code: export the setup files of study F's best designs (15aa172262e9-s0, 8/6, 8.4 kg; 2d891b7895c9-s2) from the study page and run `examples/coupling_check.py` on each. It runs continuous conduction at both points, so its top-speed row shows whether the coupled stroke settles with overlap at top speed and how far power at top reaches. If it settles within a few per cent, go on; if it does not, overlap at top speed needs the joint stroke first (6.1b).
   Done 2026-12-17: it does not settle. Uncoupled with overlap, power at top is 1.375 and 1.450 of the requirement (single pulse 1.109 and 1.097); the coupled stroke stops after one all-phase pass (change NaN, flux residual 57 to 67 %) with power at top 0.78 to 0.80. So 6.1b comes first; steps 2 and 3 wait for it (`docs/coupling-results.md`, "Overlap check on study F's two best designs").
2. Code: today `GoalSettings.single_pulse` sets one `continuous` flag for the winding scan, the stack solve, the stack sweep and every envelope (`srmapp/evaluate.py`, `continuous = not (goals ... single_pulse)`; `srmapp/goals.py` `stack_goals`, `continuous = not settings.single_pulse`). Split it by speed: continuous conduction allowed at and above a set speed (the top-speed goal point and the envelope speeds above it), single pulses below. `drive.envelope.envelope`, `min_copper_stroke` and `coupled_on_map` already take `continuous`; the envelope would need it per speed. Report the overlap at top (`phases_on_top`) as today.
3. Re-run study F's settings with the split rule and check the coupled numbers at both points.

Done when: a study has a feasible design whose coupled strokes settle at both goal points, or the owner decides otherwise.

### 6.1b Joint coupled stroke for continuous conduction (needed for 6.1)

Done 2026-12-18 (PR #71, srmapp 0.26.0): the coupled check now steps the coupling strength down part way after a failed pass and climbs back to full; all four points of study F's two overlap designs settle in 6 to 9 passes (raise `GoalSettings.max_passes`, default 4, to 12 for overlap studies). Result: coupling costs 36 to 52 % of the torque, so the coupled output is 0.49 to 0.64 of the need. Alternating coil polarity (PR #72, `coil_polarity`; PR #73 makes it a search and study setting, srmapp 0.27.0) raises that to 0.66 to 0.78 (`docs/validation/coupling/polarity/summary.md`). Study H (study F's spec with alternating poles, single pulse off, 12 passes) was started on the LattePanda on 2026-12-18; its summary goes in `docs/validation/coupling/study-h/summary.md`. If it finds nothing near 1.12, the levers left are a thicker back iron (these yokes are 6.6 and 9.3 mm), firing angles chosen under coupling (the check keeps phase A's angles for every phase), and more phases (12/8, 16/12).

### 6.2 First magnetic-only study

Partly done: studies A to G are magnetic-only studies at ratios 15 and 12 (single pulse, aluminium). Still open: ratio 8, and the time per cross-section. Original scope: ratios 8, 12 and 15, cap 20 A/mm² RMS plus the 170 A device peak, bike preset. Measure the time per cross-section. The plan estimates 45 to 60 min (`docs/superpowers/plans/2026-12-13-magnetic-design.md`, "Time per design").

Done when: the study finishes on the runner, the Pareto finalists and the time per cross-section are recorded in `docs/bike-v1-gates-results.md`, and the tracker row "Generative magnetic design of the stator and rotor" is current.

### 6.3 Optimiser (Generate stage 3)

Ax with BoTorch, qLogNEHVI, four goals, one trial at a time (spec section 8). Ax, BoTorch and CPU PyTorch are not yet in `pyproject.toml`. The test is the 4-night comparison against random sampling at ratio 12.

Done when: merged with CI green, the 4-night test is run and recorded in `docs/generate-optimiser-test.md` with its verdict, and the step report is on main (spec 8.6).

### 6.4 Free-shape poles (Generate stage 4)

Spline stator pole outlines entered as imported iron, the rotor elastic FE moved to `srmcore/solvers/elastic.py`, and a Refine action that removes low-flux rotor iron (spec section 9).

Done when: merged with CI green, the FE check on imported rotors replaces `not_run`, one refined bike design is in a study, and the step report is on main (spec 9.4).

### 6.5 Shaft-and-stack critical speed and side pull

A shaft-and-stack model with cited bearing stiffness, first critical speed at least 1.3x top speed, Dunkerley kept beside it. Add the side pull of an off-centre rotor to the air-gap check. Bearings to cover: SKF 7005 CD/HCP4A (named in the bike specs), NSK 30BNR19HTSUMP3, SKF 7006 CD/HCP4A (`docs/bearing-candidates.md`). Sources so far: `docs/research/srm-side-pull-and-critical-speed.md`.

Done when: both checks run in `srmapp.limits` on every finalist, with cited stiffness values and tests, merged with CI green.

### 6.6 Slot oil-channel cooling model

The owner's concept: oil fed from inside, channels in the stator at the middle of the slots, about 4 lamination designs stacked symmetrically to form a 3D channel. Today the tool refuses oil in a slot because no cited h exists (`docs/r5-sources.md` item 6g). This step needs a cited heat-transfer source first.

Done when: the cooling option rates a design with a cited h band, and the 20 A/mm² cap of the magnetic-only study is reviewed against it (the cap is provisional until then).

### 6.7 Full-accuracy finalists and the supplier order gate

The owner's order gate (core spec §11, rows 2026-12-11 and 2026-12-12): no jystator order until every step passes.

1. The boost check study (7843623a). Done.
2. The full search over every ratio and cooling.
3. The top 3 to 5 designs confirmed at the `full` preset. Magnetic part done 2026-12-19 (five designs pass with coupling counted, Section 2); heat rating and the detailed checks not done.
4. Detailed finalist checks: rotor stress, air gap with side pull, critical speed, shaft and bearing layout, mutual coupling.

Done when: all four steps pass and are recorded. Then the order pack can go to the owner. Nothing is ordered on a screening result.

### 6.8 Car motor

A new study preset. The study engine is generic (spec section 2, non-goals). Start only after the bike motor passes the order gate.

## 7. Owner rules for contributors

From `CLAUDE.md` unless another file is named.

Owner decisions in force:
- Magnetic design of stator and rotor comes before more heat or thermal modelling. Phase coupling is part of the ranking.
- The current-density cap of 20 A/mm² RMS (`j_limit`) plus the 170 A device peak stand in for heat in the first magnetic-only study. This is provisional until the slot oil cooling is modelled.
- Rotor stress safety factor at least 1.5 at 1.2x top speed.
- Air-gap closure at most half the gap.
- Critical speed at least 1.3x top speed with real bearing stiffness.
- No jystator order before the full simulation passes (Section 6.7).
- No trade of accuracy for speed (spec section 2, anti-goals).

Working rules:
- Work on a branch and open a pull request. The owner merges. Mark an item Done only when it is merged with CI green and its results are recorded.
- Never force-push without asking (`docs/handoff-2026-10-19-post-r3.md`).
- Every merged roadmap step gets a report `docs/reports/<step>.md` from `docs/reports/TEMPLATE.md` and a row in `docs/reports/README.md`.
- Write no new `docs/handoff-*.md` files. This page is the one exception the owner asked for. The tracker status notes carry state between sessions.
- Follow `docs/writing-plan.md`. Owner-facing text uses plain names, at most 5 lines per section, and states accuracy against the 10 to 15 % target.
- Add no new validation check unless it changes a safety margin or a design choice.
- Keep the import rules (`tests/test_import_rules.py`) and the package layering (`tests/app/test_app_layering.py`).
- Keep comments free of task or plan history.
- Do not edit `web/src/api/schema.ts` by hand. No blue in the UI (`web/src/lib/noBlue.test.ts`).
- Owner decisions go in core spec §11 (`docs/superpowers/specs/2026-09-28-srm-core-engine-design.md`). Open owner questions go in §10.
- Merged code reaches the runner only when no study runs there.

## 8. Key files

| Path | What it holds |
|---|---|
| `CLAUDE.md` | full current state, commands, architecture rules |
| `docs/superpowers/specs/2026-09-28-srm-core-engine-design.md` | core spec, open items §10, decision log §11 |
| `docs/superpowers/specs/2026-10-12-roadmap-r1-r10-design.md` | roadmap R1 to R10 |
| `docs/superpowers/specs/2026-12-07-generate-programme-design.md` | Generate stages 1 to 4 |
| `docs/superpowers/plans/2026-12-13-magnetic-design.md` | magnetic design plan, parts A to D |
| `docs/superpowers/plans/2026-12-15-joint-coupled-stroke.md` | plan behind PR #68 |
| `docs/coupling-results.md` | coupled stroke results and diagnostics |
| `docs/validation/coupling/` | study H, stack check, full-accuracy batches, polarity results and figures |
| `docs/bike-v1-gates-results.md` | bike searches, studies, finalists |
| `docs/bike-search.md` | study and CLI run guide |
| `docs/validation-report.md` | engine validation, verdict PASS |
| `docs/r3-loss-results.md`, `docs/r5-thermal-results.md` | loss and thermal results |
| `docs/r3-sources.md`, `docs/r5-sources.md` | cited sources and grades |
| `docs/research/` | research notes: power density, side pull, optimisation, iron loss |
| `docs/reports/` | one report per merged step |
| `docs/writing-plan.md` | style rules |
| `docs/remote-setup.md` | machine setup |
| `src/srmcore/` | engine: model, topology, geometry, mesh, physics, solvers, post, maps, thermal |
| `src/srmapp/study.py` | study engine and `StudySpec` |
| `src/srmapp/goals.py` | stage-2 goals and stack sweep |
| `src/srmapp/drive/coupled.py` | coupled stroke (PR #68 adds `drive/joint.py`) |
| `src/srmapp/limits.py` | hard limits |
| `src/srmapp/thermal.py`, `src/srmapp/cooling.py` | thermal rating and cooling options |
| `src/srmapp/bike_search.py` | CLI client |
| `src/srmweb/api.py` | web routes |
| `web/src/` | React app |
| `src/srmsil/`, `hil/` | control SIL and HIL |
| `examples/` | check scripts, bike specs |
| `tools/` | validation report, engine digest, digitising |
| `.github/workflows/` | CI (`ci.yml`, `slow.yml`, `hil.yml`, `bench.yml`) |
