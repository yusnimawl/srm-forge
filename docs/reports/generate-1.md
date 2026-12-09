# Generate stage 1: bike search as a study in the web app

Merged 2026-12-10, PR #58 (merge commit 3c07c7c). Versions after the merge: srmapp 0.19.0, srmweb and `web/` 0.13.0 (srmcore stays 0.8.0).
Spec `docs/superpowers/specs/2026-12-07-generate-programme-design.md` section 6. Plan `docs/superpowers/plans/2026-12-07-generate-stage-1.md`. Guide `docs/bike-search.md`.

## Goal

Run the bike search from the web app, so the owner sees progress, results and designs on one page and can open any design as a case. Done when (spec 6.8): merged with CI green, `runs/bike-full` imported and its gallery complete, the smoke study run from the web app and the CLI beside an Evaluate with the memory peak of the pair recorded.

## What shipped

- `srmapp.study`: the run engine moved out of `bike_search` (`StudySpec`, `run_all` with callbacks), design lines with `binding`, `thermal_rpm`, `length_m` and `margin`.
- `SearchSettings.stack_target_override`: the margin slider sets the stack target only. Feasibility keeps the material's margin, and a lower study margin is refused.
- Store schema v4 (`studies` table), job kind `study` on a third lane, study routes with SSE, import of a finished search folder (same machine only), study cache `<cache>-studies`.
- Server monitor (`GET /api/monitor`, status chip, Server page).
- Web pages: Generate (form), Studies, study page (progress, gallery, plots, design sheet with exports, Open as cases).
- `python -m srmapp.bike_search` is now a client of the web API: `run`, `report`, `export`, `import`.
- `srmcore.geometry.session`: an `RLock` around gmsh and SIGPIPE set to ignore again after `gmsh.initialize()`.
- The web app refuses to start with fewer than 2 workers.

## Results

| Check or measurement | Value | Where measured |
| --- | --- | --- |
| Import of `runs/bike-full` | 72 designs, 17 feasible, 10 rated, winners equal the old report | LattePanda, 2026-12-08 |
| Smoke study (6 designs) | 2 feasible, 2 rated, winner 6/4 at 21.20 kg, rated 0.72 / 1.43 kW/kg | LattePanda, study 52f8c43d, done 2026-12-10 |
| Design time in the study | 0.24 to 1.2 h each (slowest while an Evaluate shared the cores) | same study |
| Finalist rating | 5.3 h and about 5 h | same study |
| Evaluate of the ratio 15 winner beside the study | 16.05 kg, rated 1.00 / 1.87 kW/kg, equal to the search | LattePanda, 2026-12-09 |
| Memory peak, study plus Evaluate | 20.5 GB cgroup, of which 1.8 GB anonymous (rest page cache); 0 OOM kills | LattePanda cgroup |
| Memory peak, study alone | 19.1 GB cgroup (cache), anonymous 1.2 GB | same unit, after the fix |
| CLI `run`, `report`, `export` against the live service | pass | LattePanda |
| CI, smoke branch | run 48293758964 success | GitHub Actions |

Accuracy against the owner's 10 to 15 % target: this step changes no model number. EM is 15 % (La, psi_max) and 19.2 % (peak torque) off measured motors, above the target. The thermal rating is a band until a prototype is measured.

## Decisions

- 2026-12-07, owner: a status chip that links to a Server page, exports in the design sheet, Budget folded under a summary line, warnings at 16 GiB memory and under 100 GiB disk, slider minimum equal to the resolved margin (1.05 for 10JNEX900).
- 2026-12-07, builder: the import route takes a request from the server's own machine only (it reads a server path).
- 2026-12-07, builder: a study is always loss-only with rated finalists. An imported study cannot be resumed.
- 2026-12-08, builder: one smoke study through the CLI instead of one from the web form and one from the CLI. Both use the same `POST /api/studies` route and each study takes about 15 h, so a second study adds no coverage.
- 2026-12-09, builder: `srm-web.service` uses `Restart=always` (the SIGPIPE crash counted as a clean exit). Host and port moved into `~/.srmweb.env`, the file the CLI reads.
- 2026-12-09, builder: the monitor shows anonymous memory as the headline and page cache apart (page cache turned the chip amber at 16 GiB with under 2 GB held).

## Open after this step

- The study ETA reads about 3 h high (it counts a full set of finalists for each ratio).
- One OOM kill in a study stops the whole web app, because studies run inside `srm-web`.
- The Server page peak still includes page cache.
- After a Resume, a stale study cache can reopen the event stream until the page refetches (bounded).
- Some CLI tests read the real `~/.srmweb.env`.
- The `Restart=always` change is in the unit file, which is outside the repository.
- Stage 2 (goals and the stack sweep, spec section 7).

## Evidence

CI on PR #58 green before the merge. Smoke on the LattePanda 2026-12-08 to 2026-12-10 (import, one study through the CLI, Evaluate beside it). Browser check during the build (Task 11, headless Playwright on a temporary server): four pages at two widths, 0 console errors. The smoke itself did not click the Generate button in a browser; the study went through the same route from the CLI. Every task had an Opus review, and a whole-branch review and a re-review closed with no open Critical or Important finding.
