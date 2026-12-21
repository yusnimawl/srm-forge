# Generate programme: design

Initial design, 7 December 2026. Reviewed on 20 December against `a54fa12`.
The [studies](../../reports/generate-1.md) and [four goals](../../reports/generate-2.md)
have shipped. A [local shape experiment](../../validation/shape-lab/summary.md)
now tests evolutionary selection. Production integration remains open.

Authority, in this order: the roadmap paragraph "R7 rescoped as the Generate programme" (owner decisions 2026-12-06 and 2026-12-07, binding), the research report `docs/research/srm-multi-objective-optimisation.md` and its notes, then the [magnetic design plan](../plans/2026-12-13-magnetic-design.md) for implementation details. Where the research and the owner decisions differ, the decisions win. The research proposed three goals. The owner chose four.

## 1. Intent

The owner wants the best bike motor that the software can find before he orders stacks and a wound stator from jystator. Today the bike search is a command-line job: random Latin-hypercube samples, a filter, a loss-only ranking and five rated finalists per ratio. The owner reads the result from a terminal report. He wants the Autodesk Fusion generative design workflow instead:

1. Set the design box, the goals and the margin.
2. Press Generate.
3. Browse a gallery of finished designs while the study runs, then open, compare and export the ones he likes.

He also wants organic shapes: pole outlines that are not straight lines and arcs, and a rotor that loses the iron it does not need. The study must stay on the same engine, with the same validation, so the gallery numbers mean what the case numbers mean.

## 2. Goals, non-goals and anti-goals

Goals:

1. A Generate page and a live gallery in the web app, on today's engine (stage 1).
2. Four separate goals: lower weight, higher torque, higher power, lower ripple. Each mapped cross-section gives a family of stack lengths at no extra field solve (stage 2).
3. A Bayesian optimiser that picks each next design from all earlier results, and a measured test that it beats random sampling (stage 3).
4. Spline pole outlines, a rotor stress check for any rotor shape, and a Refine action that removes low-flux rotor iron (stage 4).
5. Every study runs from the web, so the owner sees progress. The bike command becomes a client of the web API.

Non-goals:

- The car motor. The study is generic, so a car study needs only a new preset later.
- Control angles or current profiles as optimiser variables. That is R9.
- A multi-fidelity rule that chooses between an EM evaluation and a thermal rating (BoTorch HVKG). Two ratings per night give it too little rated data.
- Gearbox and inverter mass models (roadmap §4).
- The air gap as an optimiser variable in stages 1 to 3. The generator rule (OD/400 clamped to 0.3 to 0.8 mm) stays (builder's call B12).

Anti-goals (things the programme must not do):

- On 7 December the owner set density and level-set optimisation aside.
  On 20 December the owner reopened topology exploration. The first experiment
  varies curved flanks and the presence of holes. Density and level-set
  approaches remain untested.
- Any trade of accuracy for speed (owner rule). A study uses the same presets, map grids, winding scan, limits and rating as a case evaluation.
- Blue in the UI. The web app is the dark Graphite theme, shadcn `base-nova` style, and `web/src/lib/noBlue.test.ts` must keep passing. Colour scales use inferno (`web/src/lib/inferno.ts`) and series use `LINE_COLORS`.
- A second direct-run path for the bike search. After stage 1 the only runner is the web job.

## 3. Constraints

| Constraint | Source | Effect on this programme |
|---|---|---|
| `srmcore` never imports `srmapp`, `srmweb` or `srmsil` | `tests/app/test_app_layering.py` | The study engine lives in `srmapp`. `srmcore` gains only the elastic solver (stage 4). |
| `srmweb` never imports gmsh, ngsolve, netgen or skfem | same | Outline thumbnails use `srmweb/geometry.py` (topology only). |
| Only `srmcore/solvers/` may import skfem, only `geometry/` and `mesh/` may import gmsh | `tests/test_import_rules.py` | The rotor elastic FE moves to `srmcore/solvers/elastic.py` and takes plain arrays. The curved sector mesh, which needs gmsh, stays in `tests/post/`. |
| `srmapp` never imports `srmweb` | layering test | The CLI client uses `urllib` from the standard library and HTTP only. |
| Fast suite under 30 min on CI, four parts | [CI](../../../.github/workflows/ci.yml) | Study tests use a fake evaluator and tiny Ax runs. Real studies go in the slow suite or on the LattePanda. |
| Python 3.12 and 3.14 on CI | `.github/workflows/ci.yml` | If Ax or BoTorch do not install on 3.14, the optimiser tests run on 3.12 only (owner decision) through `pytest.importorskip`. |
| Ax, BoTorch and CPU PyTorch go into the `web` extra | owner decision | `pyproject.toml` pins them. The CPU wheel index goes into the install docs. |
| Web work uses the shadcn and modern-web-guidance skills | owner decision | Each web plan task names the skill it follows. The skills are committed to `.claude/skills/` with their licences first (branch `web-skills`). |
| One study at a time, Evaluate keeps working | owner decision | A third job lane `study` (section 6.3). |
| A study needs its own cache directory | stroke pruning, srmapp 0.18.1 | Pruning deletes the strokes an item made. A shared cache with Evaluate would delete Evaluate's strokes. |
| Owner text: plain names, at most 5 lines a section, accuracy against the 10 to 15 % target | [writing rules](../../writing-plan.md) | Applies to gallery notes and the page lead text. |

## 4. Accuracy

The study ranks designs with the same engine as a case. The measured gaps stay. EM is 15 % off measured motors for La and psi_max and 19.2 % for peak torque (Krishnan 6/4). Both are above the owner's 10 to 15 % target. The thermal rating is a band until a prototype is measured.

Comparisons between close designs are more reliable than the absolute numbers. Two designs of one pole set and one material share most of the model error, so the order of the gallery is better than any single value in it. No source measures how much better. The gallery says this in one line under the scatter plot. The winner still needs its rated check, and the prototype test is the final check.

The optimiser (stage 3) does not change accuracy. It changes which designs get mapped.

## 5. Approaches considered

### 5.1 Shapes

| Approach | What it is | Picked | Why |
|---|---|---|---|
| A. Spline pole outlines | Pole sides and tips as B-splines with a few control offsets, as optimiser variables | Yes, stage 4, stator first | Manufacturable as laminations. Stays a few variables. Fits the imported-iron path that R2 built. |
| B. Topology optimisation | Density or level-set iron layout | No (owner, 2026-12-07) | No adjoint for torque on the moving band. Thousands of nonlinear solves. Gains are reported for SynRM and PM rotors, not for a salient SRM (Manninen et al. 2019). Thin ribs fall outside every stress model the tool has. |
| C. Field-grown rotor | Remove rotor iron where the stroke flux density is low, then re-map | Yes, as Refine (stage 4) | The owner's idea. Uses fields the tool already makes. Each step is a normal imported-iron design, checked like any other. |
| D. Field-grown stator | The same for the stator yoke | No, open for later | The stator yoke carries the cooling path and the housing fit. Start with the rotor, where mass also cuts inertia. |

### 5.2 Optimisers

| Option | Picked | Why |
|---|---|---|
| Random Latin-hypercube sampling with a filter (today) | Baseline, and stage 1 | It works now and is the test baseline in stage 3. |
| GP surrogate with qLogNEHVI (Ax 1.3 with BoTorch 0.18) | Yes, stage 3 | Ax uses qLogNEHVI up to 4 objectives. It has ask and tell, outcome constraints, mixed parameters and JSON snapshots for resume. A GP method was 45 % faster than NSGA-II on a 2D FE machine problem (Asef and Vagg). |
| Optuna 5.1 GPSampler | Fallback | Lighter, also needs CPU torch. Used only if Ax fails on the LattePanda. |
| NSGA-II, NSGA-III, SMS-EMOA on the FE (pymoo) | No | SRM EA studies need 559 to about 50 000 designs. At about 19 min a design and about 30 a night that is weeks. |
| Kriging with NSGA-II on the model | No | Adds a second model with no gain over qLogNEHVI at this budget. |

## 6. Stage 1: Generate page, gallery, study lane, CLI client, import

Stage 1 changes no physics. It moves the bike search into the web app as a generic study and builds the gallery on today's numbers. Ripple shows "–" until stage 2.

### 6.1 What the user sees

The nav gains **Generate** as its first item. `/search` stays reachable (builder's call B1).

Generate page, `/generate`:

```
┌ Generate ───────────────────────────────────────────────────────────────┐
│ Preset  [ Bike ▾ ]   Name [ bike 2026-12-08        ]                    │
│                                                                         │
│ Load (hard minimum)              Box                                    │
│  Peak power      [ 30 ] kW        Outer diameter ≤ [ 200 ] mm           │
│  Continuous      [ 12 ] kW        Total length   ≤ [ 180 ] mm           │
│  Bus             [300] V (max 420)  Pole sets  [x]6/4 [x]8/6 [x]12/8 .. │
│  Phase current ≤ [170] A          Material   [ 10JNEX900 ▾ ]            │
│                                                                         │
│ Speed            ( ) one speed: base [ ] top [ ] r/min                  │
│                  (•) ratio sweep: wheel [1326] r/min, base/top [0.333]  │
│                      ratios [ 8, 12, 15 ]                               │
│ Cooling          [x] jacket  [ ] end spray (refused: no oil data)       │
│                                                                         │
│ Margin   1.00 ├──────────────●──┤ 1.30   1.232                          │
│          below 1.232 the 12 % loss-torque allowance is not covered      │
│                                                                         │
│ Budget   designs per run [200]  seeds [0, 1]  shortlist [12]           │
│          per pole set [3]  preset [screening ▾]  rate top [5]           │
│          Estimate: 72 runs of up to 12 designs, about 9 nights          │
│                                                                         │
│                     [ Import setup ]   [ Generate ]                     │
└─────────────────────────────────────────────────────────────────────────┘
```

The Bike preset fills every field from `examples/bike_search.json`. The estimate uses the mean design time of earlier studies at the same preset (section 6.5). A field error shows under its field, as on the case form.

Study page, `/studies/:id`, the gallery:

```
┌ bike 2026-12-08 · running ───────────────────────────────── [Cancel] ──┐
│ Progress  ratio 12 · jacket · seed 1 · designs 7/12 · rated 0/5        │
│           ███████████░░░░░░░  ETA 3 h 10 min   now mapping: [8/6 ⊙]    │
├────────────────────────────────────────────────────────────────────────┤
│ Filter  feasible [x]  rated [ ]  pole set [all ▾] ratio [all ▾]        │
│ Sort    [ mass ▲ ▾ ]                                                    │
│ Plot    x [mass ▾]  y [torque ▾]  colour [ripple ▾]  [scatter|parallel]│
│ ┌───────────────────────────────┐                                       │
│ │  · ·   ●                      │  Close designs compare better than   │
│ │    ●  ●   ·                   │  absolute values: EM is 15 to 19 %   │
│ │ ●      ·                      │  off measured motors.                │
│ └───────────────────────────────┘                                       │
├────────────────────────────────────────────────────────────────────────┤
│ ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐                     │
│ │ [⊙ 8/6]  │ │ [⊙ 6/4]  │ │ [⊙ 12/8] │ │ [⊙ 8/6]  │                     │
│ │ 8/6 ×12  │ │ 6/4 ×12  │ │ 12/8 ×15 │ │ 8/6 ×15  │                     │
│ │ 198×74 mm│ │ 192×88 mm│ │ 200×61 mm│ │ 170×90 mm│                     │
│ │ 19.1 kg  │ │ 21.4 kg  │ │ 17.9 kg  │ │ 18.6 kg  │                     │
│ │ 216 N·m  │ │ 230 N·m  │ │ 172 N·m  │ │ 175 N·m  │                     │
│ │ 33.0 kW  │ │ 31.2 kW  │ │ 30.8 kW  │ │ 32.1 kW  │                     │
│ │ ripple – │ │ ripple – │ │ ripple – │ │ ripple – │                     │
│ │ 0.91/1.58│ │ unrated  │ │ unrated  │ │ unrated  │                     │
│ │ ✓ feasible│ │ ✓ feasible│ │ ✗ no stroke│ │ ✓ feasible│               │
│ │ binds: power│ │ binds: OD│ │ at 19 890 │ │ binds: torque│            │
│ │ [□] compare │ ...                                                    │
│ └──────────┘ └──────────┘ └──────────┘ └──────────┘                     │
│ Selected 2/6: [Compare] [Open as cases] [Export setup] [Export DXF]    │
└────────────────────────────────────────────────────────────────────────┘
```

The numbers in the sketch are examples, not results.

Card contents: lamination thumbnail (outline SVG), pole set and ratio, OD x stack in mm, active mass, EM torque at base speed, EM power at top speed, ripple, rated continuous and peak kW/kg when rated (else "unrated"), a feasibility chip, and the binding limit. Cards appear as each design line is written. A card click opens a side sheet with the design's notes, limits and loss points.

The scatter plots any two goals with the third as colour (inferno). Feasible designs are filled markers and infeasible ones are hollow. The parallel-coordinates view shows all four goals (Plotly `parcoords`) and its axis brushes act as filters. Compare shows up to 6 selected designs side by side in a table. Open as cases makes one stale draft case per selected design. Export writes the setup file or the DXF of one design.

Studies list, `/studies`: name, status, origin (run or import), designs, feasible, rated, created. The runs list `/runs` is unchanged.

Server monitor, `/server`: memory of srm-web and of every other user unit with a memory limit against its 20 GiB soft and 24 GiB hard limits (with soft-limit hits and kills), swap, CPU, free disk against the 60 GiB stop line, and what each job lane runs. A status chip under the brand in the sidebar (in the header on a phone) links to it. The page reads `GET /api/monitor`, which reads cgroup, `/proc` and `statvfs` data only (plan Task 9, design in `docs/research/web-ui-generate-stage-1.md`).

### 6.2 Data model

**Study spec** (`srmapp.study.StudySpec`, frozen Pydantic, `extra="forbid"`). It generalises `BikeSpec`:

| Field | Meaning |
|---|---|
| `name` | Free text, for the list |
| `requirements` | `Requirements` fields. With `ratios` set, `peak_torque_nm`, `base_speed_rpm`, `max_speed_rpm` and `cooling` are derived, as `BikeSpec` does now (`DERIVED`). |
| `speed` | `None` (one speed set from `requirements`) or `{wheel_rpm, base_share, ratios}` |
| `coolings` | name → `CoolingSetup`, at least one |
| `seeds` | at least one |
| `settings` | the `SETTING_KEYS` of today's `BikeSpec` plus `pole_sets` and `materials` (the form has both). A key left out keeps its `SearchSettings` default, so the run hash of today's specs does not change. |
| `margin` | `None` (default) or 1.00 to 1.30, and only with `stack_solve`. `None` means today's formula: 1.232 for 10JNEX900 (grade B), another value for another grade. It is never a setting and never reaches `SearchSettings.margin`, which is the feasibility margin (section 6.2.1). |
| `finalists` | 1 to 10, default 5, per (ratio, cooling). See section 6.2.2 |
| `preset_name` | `"bike"` or `None`, for display only |

Stage 1 runs a loss-only search with rated finalists. In stage 2, `rate=false` selects a magnetic-only study with an explicit `settings.j_limit` and no thermal rating. In both modes, `StudySpec` has no `loss_only` field and a `BikeSpec` without `loss_only` does not convert. A one-speed study (`speed` None) uses ratio 1.0 in its run keys and design ids.

`BikeSpec` stays as a loader for the example JSON files. It converts to `StudySpec` with `speed` set (builder's call B2). `run_keys`, `requirements_for`, `settings_for` and `run_hash` move to `srmapp.study` unchanged, so a study's run hash equals the bike search's for the same inputs.

#### 6.2.1 Margin

The slider sets the stack target of the stack solve only, like the safety factor on the load in Autodesk (owner, 2026-12-07). Today the stack target is `max(resolved_margin, 1.10) x (1 + rated_allowance)` = 1.232, and the slider default is that number. Feasibility does not move: a design is feasible when its EM worst ratio is at least `resolved_margin` (1.05 for 10JNEX900, grade B), as now.

A new `SearchSettings.stack_target_override: float | None = None` carries the slider. `stack_target` returns it when set, else today's formula. A study sets it only when the slider differs from the formula's value, so a default study has `None`. `run_hash` leaves the field out of the hashed text when it is `None`, so a default study's run hash equals today's for the same srmapp version (builder's call B3). Below 1.232 the 12 % allowance for the loss torque is no longer covered, and the form says so. The thermal rating of the finalists is unchanged. It still asks for shaft torque.

#### 6.2.2 Which designs are rated

The [magnetic design plan, C10](../plans/2026-12-13-magnetic-design.md)
and [pick_finalists](../../../src/srmapp/study.py) distinguish two modes.
Both keep at most one stack per cross-section.

- **Rated.** Keep the stage 1 order, including after backfill. Rank feasible designs by descending EM peak kW/kg, then lower continuous loss per kg and lower mass. Rate finalists per ratio and cooling. The lightest feasible rated design wins, with higher rated continuous kW/kg breaking ties.
- **Magnetic only.** Use feasible designs with four finite goals. On the Pareto front pick the lightest, highest base torque, highest top power, lowest ripple and most balanced, in that order. Balance maximises the smallest normalised score. Skip previously selected cross-sections. Truncate for fewer picks. For extra picks, maximise the minimum normalised Euclidean distance to earlier picks. Return unrated finalists without a winner.

A study setup carries the study's winding limits but still uses Auto.
See [the reproduction check](../../reviews/2026-12-20-recovery-review.md).

**Study record** (store schema v4, new table):

```
CREATE TABLE studies (
  id TEXT PRIMARY KEY, name TEXT NOT NULL, origin TEXT NOT NULL,   -- 'run' | 'import'
  spec TEXT NOT NULL,            -- StudySpec JSON
  job_id TEXT,                   -- NULL for an import
  dir TEXT NOT NULL,             -- absolute path of the study folder
  created TEXT NOT NULL)
```

The v3 to v4 migration adds this table and its index only, as v2 to v3 did. Status comes from the job. An imported study reads as `done`.

**Study folder** `<SRMWEB_STUDY_DIR>/<study id>/` (new setting, default `studies/` beside `srmweb.db`):

| File | Content |
|---|---|
| `search.jsonl` | The design, run, rated and interrupted lines, in today's `design_line` format. One file per study is the record. |
| `setups/*.srm-setup.json` | Finalists and winners, as `export_setups` writes now |
| `strokes-before.json` | The stroke-pruning snapshot |
| `lock` | The study lock, as now |

Keeping the JSON-lines format means one writer, one reader (`read_lines`, `winners`) and a direct import of `runs/bike-full`. Stage 1 adds these fields to each design line (old lines lack them and the gallery shows "–"):

| Field | Meaning |
|---|---|
| `torque_nm` | EM envelope torque at base speed for the chosen winding |
| `power_w` | EM envelope power at top speed |
| `torque_ratio`, `power_ratio` | The ratios the feasibility test uses |
| `length_m` | Stack plus both end windings |
| `binding` | One short text: the limit closest to failing for a feasible design, or the first failure for an infeasible one (rule below) |

Binding rule (builder's call B4). For an infeasible design, the first of: a failed hard limit, a stage-1 reason, the thermal reason with its speed, the worse ratio below `resolved_margin`. For a feasible design, the smallest headroom among the torque ratio over `resolved_margin`, the power ratio over `resolved_margin`, OD over its limit, length over its limit, mass over its limit, and, when rated, the thermal headroom in K divided by 20 K. The comparison uses each headroom as a fraction of its limit.

**Study cache.** All studies share one cache directory, `SRMWEB_STUDY_CACHE` (default `<SRMWEB_CACHE_DIR>-studies`), never the web app's cache (builder's call B5). Only one study runs at a time, so pruning is safe. Maps are reused across studies. The 60 GB free-disk check and the `/tmp` refusal stay. The cache page shows this directory's size separately and does not clear it while a study runs.

### 6.3 Job kind, lane and events

- New job kind `study`, request `StudyRequest {study_id}`. Steps: `queued`, `designs`, `rating`, `saved`. `designs_done` and `designs_total` count designs across all run keys. `points_done` and `points_total` follow the current map, as the search job does now.
- New lane `study`. `LANES = ("main", "quick", "study")` and `LANE_OF["study"] = "study"`. One study runs, later ones queue FIFO. Evaluate, validate and losses keep the main lane and run beside a study. Both use `settings.workers` processes. They share the CPU and nothing gives either one priority (builder's call B6). The service memory caps (`MemoryHigh=20G`, `MemoryMax=24G`) now cover a study plus an Evaluate, and stage 1 measures the peak of that pair on the LattePanda.
- Progress gains `run_key` (ratio, cooling, seed), `rated_done`, `rated_total` and `current_design` (the `Design` JSON being mapped, about 2 KB) so the strip can draw the outline.
- ETA: the mean `seconds` of this study's finished designs times the designs left, plus `rating_budget` times the finalists left. With fewer than 3 finished designs, the mean of the last 20 design lines of earlier studies at the same preset. With neither, no ETA.
- Cancel stops at the next design boundary, through the `stop` callback `run_all` already takes. Resume is a new `study` job on the same study id. It runs `run_all` on the same folder, which skips finished designs exactly as now. A changed srmapp or srmcore version gives a refusal with the run-hash message and a "Copy as new study" button.
- A machine restart marks the running study job `interrupted` (existing runner rule). The service does not resume it by itself (builder's call B7). The study page shows Resume.

Routes (under `/api`, cookie auth as now):

| Route | Purpose |
|---|---|
| `POST /studies` | Body `StudySpec`. Validates, creates the record and folder, queues the job. 201 with `{study_id, job_id}`. 422 with field paths on a bad spec. |
| `GET /studies` | List |
| `GET /studies/{id}` | Record, spec, job, counts, winners (`srmapp.bike_search.winners` moved to `srmapp.study`) |
| `GET /studies/{id}/designs?after=N` | Design and rated lines from line N on, as JSON. The gallery loads with it. |
| `GET /studies/{id}/events?after=N` | SSE. `progress` events carry `JobOut`, as `/jobs/{id}/events` does. `design` events carry one line and its line number. A reconnect sends the last number it saw. `end` closes. |
| `POST /studies/{id}/resume` | New `study` job. 409 while one is active. |
| `POST /studies/{id}/cancel` | Cancels the active job |
| `DELETE /studies/{id}` | Removes record and folder. 409 while active. Never touches the cache. |
| `POST /studies/import` | Body `{path, name, spec?}`. Reads `search.jsonl` from a folder on the server. Only a request from the server's own machine is accepted: client address loopback or equal to `SRMWEB_HOST`, which is the Tailscale address on the LattePanda (403 otherwise). Copies the folder into the study dir and checks every line parses. The lines alone cannot rebuild a spec, so the body may carry one; without it the study has `spec: null`, and its setup, case and resume routes answer 409. The recorded run hashes and versions go into `provenance.json` in the study folder (B19). An imported study cannot be resumed. |
| `GET /studies/presets/bike` | The Bike preset for the form, with the margin formula's value |
| `DELETE /settings/study-cache` | Clears the study cache. 409 while a study runs. |
| `GET /studies/{id}/designs/{design}/outline.svg` | Thumbnail from `srmweb.geometry` |
| `GET /studies/{id}/designs/{design}/setup` | Setup file (`setup_document` of `finalist_inputs`) |
| `GET /studies/{id}/designs/{design}/dxf` | DXF (`topology.dxf_io.write_dxf`) |
| `POST /studies/{id}/designs/{design}/case` | Stale draft case, origin `study`, label `<study name> · <design id>` |

The `design` id in a route is the line's `id` plus its run key, because one candidate id can appear under two coolings (builder's call B8: `<ratio>-<cooling>-<seed>-<id>`).

### 6.4 CLI as a client

`python -m srmapp.bike_search` keeps its three subcommands and loses its direct-run path:

| Command | Now | After stage 1 |
|---|---|---|
| `run SPEC OUT_DIR --cache-dir DIR` | Runs in the process | `run SPEC [--url URL]`: POST `/api/studies`, then follow the SSE stream and print one line per design, as now. Ctrl-C stops following and leaves the study running. |
| `report OUT_DIR` | Reads the file | `report STUDY_ID`: reads `/api/studies/{id}`, prints the same table (`format_report`) |
| `export SPEC OUT_DIR` | Writes setups | `export STUDY_ID OUT_DIR`: downloads the finalist and winner setup files |
| (none) | | `import DIR NAME [--spec SPEC]`: calls `POST /api/studies/import` |

The server URL comes from `--url`, else `SRMWEB_URL`, else `http://{SRMWEB_HOST or 127.0.0.1}:{SRMWEB_PORT or 8000}`. On the LattePanda `srm-web.service` binds the Tailscale address, so `127.0.0.1` does not connect there.

The client logs in with `POST /api/login` and the token in `~/.srmweb_token`, then keeps the session cookie (builder's call B9: no new bearer-token header, so `srmweb.auth` stays unchanged). It uses `urllib.request` and `http.cookiejar` only. The default URL is `http://127.0.0.1:8000`. `docs/bike-search.md` is rewritten for this. The systemd service line for the bike search goes away, because `srm-web.service` now runs studies.

### 6.5 Changes by package

`srmapp`:
- New `srmapp/study.py`: `StudySpec`, run keys, requirements and settings per key, `run_all` (moved from `bike_search.py`, with `on_line` and `on_current` callbacks added), finalist rating, setup export, `winners`, `binding`. `bike_search.py` keeps the spec loader, the CLI and the HTTP client.
- `design_line` gains the fields of section 6.2. `Evaluation` already holds the envelope, so this needs no new solve.
- `srmapp` version 0.19.0.

`srmweb`:
- `store.py`: schema v4, `studies` table, `create_study`, `get_study`, `list_studies`, `delete_study`, `recent_design_seconds(preset, n)`.
- `jobs.py`: lane `study`, kind `study`, `STEPS["study"]`, `run_study_job`.
- `config.py`: `SRMWEB_STUDY_DIR`, `SRMWEB_STUDY_CACHE`.
- `api.py`: the routes above. `schemas.py` and `results.py`: `StudyIn`, `StudyOut`, `DesignLineOut`.
- OpenAPI dump and `web/src/api/schema.ts` regenerated.
- srmweb 0.13.0.

`web/` (0.13.0), following the shadcn and modern-web-guidance skills:
- `pages/GeneratePage.tsx`, `pages/StudyPage.tsx`, `pages/StudiesPage.tsx`. Routes `/generate`, `/studies`, `/studies/:id`. Generate is first in the nav.
- `components/generate/`: `StudyForm`, `MarginSlider` (shadcn Slider, keyboard steps of 0.01), `ProgressStrip`, `DesignCard`, `GalleryPlots` (scatter and parcoords on `plotTheme`), `CompareTable`, `DesignSheet`.
- `lib/study.ts`: line parsing, filters, sort, binding text, card numbers. `api/useStudyEvents.ts`: the SSE hook with `after`.
- New shadcn components as needed (`slider`, `checkbox`, `toggle-group`), added with the shadcn CLI.
- Under `prefers-reduced-motion`, new cards appear without animation and the strip shows a still outline.
- Checked at desktop width and at 375 px.

### 6.6 Import of `runs/bike-full`

The 2026-12-05 full search finishes as is, under the CLI it was started with. When its log shows the last ratio done, the owner (or the session) calls `POST /api/studies/import` with `runs/bike-full` and the name "bike full 2026-12-05". The spec comes from `examples/bike_search.json`. The lines carry srmapp 0.18.1, so the importing code cannot recompute their run hashes. The import checks instead that every line has one recorded `run_hash` per run key and one recorded srmapp and srmcore version, and stores those with the study (builder's call B19). The import copies the folder (79 lines on 2026-12-07, about 1 MB), never the cache. Old lines lack the stage-1 fields, so their cards show "–" for torque, power and binding (builder's call B10: no backfill in stage 1, a backfill from cached maps comes in stage 2).

### 6.7 Tests

| Test | Where | What it checks |
|---|---|---|
| Spec round trip and refusals | `tests/app/test_app_study.py` | `StudySpec` from `BikeSpec` gives the same run keys and run hashes as today, a bad key gives a field error |
| Binding rule | same | Each branch of the rule on hand-made lines |
| `run_all` with a fake evaluator | same | Lines, resume after a stop, stroke pruning, the low-disk stop, all without FE (monkeypatched `run_search` and `evaluate_design`) |
| Store migration | `tests/web/test_web_store.py` | v3 file opens as v4 with its jobs and cases kept |
| Lane | `tests/web/test_web_jobs.py` | A study and an evaluate run at the same time, a second study queues |
| Routes and SSE | `tests/web/test_web_studies.py` | Create, list, designs `after`, `design` events, resume, cancel, delete, import refusal off loopback, export setup and DXF |
| Import | same | A 6-line fixture folder imports, a broken line gives 422 |
| CLI client | `tests/app/test_app_bike_client.py` | Against a uvicorn server on a free port in a thread with the fake evaluator: login from a token file, run, report, export |
| Web units | `web/src/lib/study.test.ts`, `DesignCard.test.tsx`, `ProgressStrip.test.tsx` | Filters, sort, "–" for missing fields, binding text, no blue |
| Real smoke study | LattePanda, by hand | `examples/bike_search_smoke.json` through the web, end to end, with an Evaluate running beside it. Peak memory recorded. |

All fast tests use the fake evaluator. The CI part `app` or `rest` grows by an estimated 1 to 2 min.

### 6.8 Done when

1. Merged to main with CI green.
2. `runs/bike-full` is imported and its gallery renders with every card.
3. The smoke study ran from the Generate page and from the CLI client on the LattePanda, an Evaluate ran beside it, and the peak memory of the pair is in the step report.
4. The step report `docs/reports/generate-1.md`, the project doc and the tracker are updated.

## 7. Stage 2: four goals and the stack sweep

### 7.1 Goals

| Goal | Direction | Value |
|---|---|---|
| Weight | lower | Active mass, kg (`Evaluation.mass_kg`) |
| Torque | higher | EM envelope torque at base speed, N·m |
| Power | higher | EM envelope power at top speed, W |
| Ripple | lower | Section 7.2 |

The required torque and power are a hard minimum, scaled by the margin. A design below it is infeasible and has no goal values in the plots' feasible set.

### 7.2 Ripple definition

Ripple is peak-to-peak over mean shaft torque over one stroke of the simulated drive. It is computed at two points:

1. Base speed with the required peak torque.
2. Top speed with the required peak power (torque = P / omega at top speed).

The design's ripple is the larger of the two. Both values go into the design line (`ripple_base`, `ripple_top`, `ripple`).

Computation at one point, with no new field solve:

1. Take the least-copper stroke at that speed from the drive model (`min_copper_stroke`) at EM torque = required shaft torque x (1 + `RATED_ALLOWANCE`). The allowance stands in for the loss torque, as in the stack target (builder's call B11).
2. Read phase A torque along the stroke from the map's T(θ, i) at the stroke's current.
3. Sum the q phases, each shifted by one stroke angle (`drive.envelope.line_current`, as `report.torque_ripple` does now).
4. Subtract the constant loss torque (required torque x `RATED_ALLOWANCE`) to get shaft torque.
5. Ripple = (max − min) / mean of that sum.

No stroke at the point means the design fails the hard minimum there, and ripple is not set. `report.torque_ripple` moves to `srmapp.drive` so the report and the study share one function. The report keeps its base-speed finding.

### 7.3 Stack sweep

Each mapped cross-section gives several designs by the exact restack (`turns.restack`). No new field solve is needed. The sweep runs after the stack solve. It takes 5 stacks spaced evenly from the solved (shortest) stack to the longest stack the length limit allows, capped at 1.2 x OD (builder's call B13). Each stack gets its own winding choice, limits, loss proxy and ripple. Each becomes one design line with `cross_section` (the candidate id) and `stack_m`. The gallery groups a cross-section's cards and draws its stacks as one line in the scatter.

The winding scan per stack takes minutes in density mode (about 6x slower than wire mode, `docs/winding-scan-profile.md`). Five stacks add an estimated 30 to 60 % to a design's time. The stage plan measures it.

### 7.4 Backfill

`POST /api/studies/{id}/backfill` (study lane) recomputes torque, power, ripple and binding for old lines whose maps are still in the study cache. Lines whose maps were evicted stay "–".

### 7.5 Tests and done

Test ripple on flat and square strokes, restacking against a separate evaluation,
and backfill on a cached fixture and a cache miss. Check the four goals and
stack families against the [backend report](../../reports/magnetic-goals-backend.md)
and [web report](../../reports/generate-2.md).

The legacy `runs/bike-full` import keeps its original results. The review
removed its backfill from stage acceptance. Backfill remains optional for
matching cached maps. No successful legacy backfill is claimed.

### 7.6 Open questions

1. Is 5 stacks per cross-section right, or should the count follow the spread between the shortest and longest stack?
2. Does the top-speed ripple at continuous conduction match the SIL's ripple for the same stroke? A check against `srmsil` on the winner would tell.
3. Should ripple be measured at the rated continuous point too? It is not one of the owner's two points.

## 8. Stage 3: Bayesian optimiser

### 8.1 What the user sees

The Generate page gains **Search method**: Random (today) or Optimiser (default once the test passes). It also gains **Seed from earlier studies** with a list of matching studies. The study page gains a hypervolume-against-designs plot and a marker on the gallery for designs the optimiser proposed.

### 8.2 Method

- Ax `Client` with BoTorch, qLogNEHVI, 4 objectives (weight, torque, power, ripple). One trial at a time, because one design uses all workers (builder's call B14).
- One Ax experiment per (ratio, cooling). Seeds set the random start designs only. The budget counts trials, and the random arm of the test counts mapped cross-sections, so both count the same thing (builder's call B20).
- Parameters: pole set (choice over the allowed sets) and the generator's unit coordinates `u0`, `u2` to `u7` (OD, rotor diameter share, pole arcs, yokes, shaft). `u1` (stack) is not a parameter, because the stack solve and the sweep set it. Turns and paths are not parameters, because `turns.choose_turns` enumerates them.
- Outcome constraints: torque ratio and power ratio at least `resolved_margin`. The continuous-loss heat proxy constraint is off until two finalists are rated; then its threshold is the largest proxy among the finalists that pass the rating x 1.1, recalibrated after each rating round (builder's call B21; research Q2).
- Objective thresholds (the hypervolume reference point): mass at most `max_mass_kg` (or the 90th percentile of the seed set), torque and power at least margin x required, ripple at most 1.0.
- Closed-form refusals (validator, fit, length, stage 1, hard limits) happen before any solve. A refused proposal is marked abandoned and does not count against the budget. If more than 20 % of proposals are refused, the study notes it (builder's call B15).
- Swept stacks: the proposed cross-section's swept designs are all attached as completed trials with their stack as a fixed parameter (open question 1).

### 8.3 Seeding and resume

Seeding attaches the design lines of earlier studies with equal requirements, materials, preset, ratio and cooling. A line without unit coordinates gets them by inverting the generator's `_machine` formulas, which are closed form (builder's call B16). New lines store `u` from stage 3 on.

The Ax client is saved as JSON in the study folder after every completed trial, through a temp file and `os.replace`. On resume, the snapshot is loaded and any design line not in it is attached, so a crash loses at most the design in progress.

### 8.4 Dependencies

`ax-platform`, `botorch` and CPU `torch` go into the `web` extra, pinned. The install docs name the CPU wheel index. If they do not install on 3.14, the optimiser tests skip there and run on 3.12 (owner decision).

### 8.5 The 4-night test

Two arms on one requirement set: the bike spec at ratio 12, jacket, `screening`, margin 1.232.

| Arm | Method | Budget |
|---|---|---|
| Random | Today's Latin-hypercube funnel | 2 nights, about 60 mapped designs |
| Optimiser | Ax qLogNEHVI, cold start (no seeding) | 2 nights, the same number of mapped designs |

Both arms start from the same 12 Latin-hypercube designs, which count in both budgets. The metric is the hypervolume of the feasible set over the four goals, normalised per goal by the reference point, after each design. Pass rule (builder's call B17): the optimiser's hypervolume at the end is at least 1.2 times the random arm's, and the optimiser reaches the random arm's final hypervolume within 60 % of the budget. If it fails, Random stays the default and the optimiser stays selectable with a note. The result goes into `docs/generate-optimiser-test.md`.

### 8.6 Tests and done

Tests: an Ax run of 8 trials on a cheap analytic 4-objective function with one constraint (fast suite, 3.12, about 1 min), snapshot and resume equality, seeding by inversion of `_machine` to 1e-12, abandoned proposals. Done when merged with CI green, the 4-night test is run and recorded with its verdict, and the step report is on main.

### 8.7 Open questions

1. How to give the GP the swept stacks: as trials with a fixed stack parameter, or one trial per cross-section with the best stack only.
2. One GP with the pole set as a categorical, or one GP per pole set (the research's start).
3. Should the air gap become a parameter here, as the old R7 list asked, with the gap-closure limit as its check?
4. Time per qLogNEHVI proposal on the LattePanda with 4 objectives and a few hundred points (not measured, research gap).

## 9. Stage 4: organic shapes

**20 December prototype.** The offline search uses tangent arcs and optional
stator and rotor windows. Its whole-rotor FE check lives in the solver layer.
SRM Web presents imposed-current results under Shapes. Production Generate,
the spline plan below and imported-rotor acceptance in hard limits remain open.

### 9.1 Spline pole outlines

The stator pole first. Each pole side becomes a cubic B-spline with 3 normal offsets from today's straight side, plus a tip offset, as optimiser parameters, mirrored about the pole axis. The outline is sampled into short lines (`IronLine`, step at most `topology.imported.STEP`) and enters the engine as `ImportedIron` through the R2 path (builder's call B18: no new segment kind, so the schema, DXF and checks stay as they are). `check_iron` keeps the web-width rule (max(1 mm, 2 x lamination thickness)) and every other rule. The rotor pole follows after the stress check below exists.

### 9.2 Rotor elastic FE in the tool

The test-only plane-stress FE (`tests/post/rotor_elastic_fe.py`, `elastic_fe_mesh` and `rotor_elastic_fe`) moves to `srmcore/solvers/elastic.py`. It takes plain arrays: nodes, triangles, density, Young's modulus, Poisson's ratio, omega, bore and tip radii. Only `solvers/` may import skfem, so the move fits the import rules. The curved half-pole sector reference (`sector_fe`, `_curved_mesh`) uses gmsh and stays in `tests/post/` as the check on the moved code.

`srmapp.limits.hard_limits` uses the analytic `rotor_stress` inside its validity box (V6 passed there) and the FE outside it and for imported iron. Today imported iron reads `not_run`, which a search rejects. The FE result gives a safety factor at `OVERSPEED` x top speed against the strength after the grade allowance, the same rule as now.

### 9.3 Refine

A gallery card or a case gets **Refine rotor**. It runs as a study-lane job on one design:

1. Take the stroke fields at the rated peak point (or the base-speed peak stroke if the design is unrated).
2. Mark rotor elements whose largest |B| over the stroke is below a threshold and that lie more than one web width from the air gap and the bore.
3. Turn the marked region into hole loops: contour, smooth, simplify to lines with corner fillets.
4. Check the web width, run the FE stress check, re-map, re-run the winding choice.
5. Repeat while mass falls by more than 1 % a step and every limit passes.

Each step is a new design line with `parent` set, so the gallery shows the chain.

### 9.4 Tests and done

Tests: the moved FE equals the old test results on the V6 lattice points it covered. A spline pole with zero offsets equals the parametric pole's map to the mesh tolerance. Refine on the 8/6 screening case keeps every limit and lowers mass. Done when merged with CI green, the FE check on imported rotors replaces `not_run`, one refined bike design is in a study, and the step report is on main.

### 9.5 Open questions

1. Is the EM static mesh fine enough at hole corners for the stress peak, or does the FE need its own refinement there? The sector FE answers this for fillets only.
2. Refine's |B| threshold and the number of steps.
3. Holes only, or cut-ins from the rotor bore too?
4. Rotor holes change inertia and unbalanced pull. Does the bearing check need them?
5. Splines on the rotor pole: after the stress check, or never?
6. Does the stack supplier (jystator) accept the hole shapes, and what is their minimum web?

## 10. Order and size

| Stage | Size | Depends on |
|---|---|---|
| 1 Generate page and gallery | large (web and API) | the `web-skills` PR |
| 2 Four goals and stack sweep | medium | stage 1 |
| 3 Optimiser and the 4-night test | medium plus 4 nights | stage 2 (goals) |
| 4 Organic shapes | large | stage 3 for splines as variables, none for the FE move and Refine |

## 11. Builder's calls

Calls this design makes that the owner decisions did not settle:

- B1. `/search` stays reachable after stage 1. Generate is first in the nav. Removal of the old search is decided after stage 3.
- B2. `BikeSpec` stays as a loader of the example files and converts to the generic `StudySpec`, so run hashes do not change.
- B3. The margin slider sets only the stack target, through `SearchSettings.stack_target_override` (None at the default, and left out of the run hash then). Feasibility stays at `resolved_margin`. Below 1.232 the form warns that the 12 % loss-torque allowance is not covered. (Owner decision 2026-12-07 on the intent.)
- B4. The binding limit is the first failure for an infeasible design and the smallest fractional headroom for a feasible one.
- B5. All studies share one cache directory, separate from the web app's cache, so stroke pruning cannot delete Evaluate's strokes.
- B6. A study and an Evaluate share the CPU with no priority. Stage 1 measures their joint memory peak.
- B7. A study interrupted by a restart waits for the owner to press Resume.
- B8. A design id in a route is `<ratio>-<cooling>-<seed>-<id>`, because one candidate can appear under two coolings. From stage 2 the stack sweep adds `-s<k>` (stack index 0 to 4), because one cross-section then gives five designs.
- B9. The CLI logs in with the token file and uses the session cookie. No bearer header is added.
- B10. The import does no backfill. Old lines show "–" for new fields unless a cached-map backfill succeeds.
- B11. Ripple strokes use EM torque = required x 1.12 and subtract the constant 12 % as the loss torque. No per-point loss solve.
- B12. The air gap stays rule-set in stages 1 to 3 (open question in stage 3).
- B13. The stack sweep takes 5 stacks from the solved stack to the length limit (capped at 1.2 x OD).
- B14. The optimiser proposes one design at a time.
- B15. Closed-form refusals are abandoned trials that do not count against the budget. Above 20 % the study notes it.
- B16. Seeding inverts the generator formulas to recover unit coordinates from old design lines.
- B17. The 4-night test passes at 1.2 x the random arm's hypervolume and the random arm's final hypervolume reached within 60 % of the budget. Both arms share 12 start designs.
- B18. Spline outlines are sampled into lines and enter as imported iron. No spline segment kind is added.
- B19. The import of `runs/bike-full` checks and stores the recorded run hashes and versions; it does not recompute them.
- B20. One Ax experiment per (ratio, cooling); seeds set only the random starts; the budget counts trials, the random arm counts mapped cross-sections.
- B21. The heat-proxy constraint is off until two finalists are rated, then threshold = largest passing finalist proxy x 1.1.
- Finalist selection follows section 6.2.2. Only magnetic-only studies use the four-goal Pareto spread.
- Jystator question for stage 4 (owner's email): which rotor holes and cut-ins they can make, and their minimum rib width.
