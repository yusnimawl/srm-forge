# Open-source software for multi-objective optimisation of expensive simulations, and running it as a long web job

Checked 2026-12-06. Version, date, licence and Python data come from the PyPI JSON API (`https://pypi.org/pypi/<name>/json`) and repository activity from the GitHub API (`https://api.github.com/repos/<owner>/<repo>`), both queried on 2026-12-06.

## Libraries: BoTorch/Ax, pymoo, Optuna, SMT, Nevergrad, OpenMDAO (features, maturity, maintenance, install size, Python 3.14)

### Takeaway
All six projects are maintained in late 2026: each repository had commits in the last week. Three serve this case best. Ax/BoTorch is the strongest choice for 10 to 20 min evaluations: it uses qLogNEHVI up to and including 4 objectives and supports outcome constraints, ask/tell and JSON or SQL snapshots, but it brings in a roughly 210 MB CPU torch wheel. Optuna 5.x gives the simplest resumable storage and an existing dashboard, and its GPSampler now covers constrained multi-objective Bayesian optimisation (BO). pymoo is light (about 5 MB) and right for evolutionary algorithms (EA) on a cheap surrogate, but it is too sample-hungry to run directly on a 20 min FEA.

### Cited Findings
**Versions, dates and licences (PyPI, 2026-12-06)**
- ax-platform 1.3.1, released 2026-06-09, MIT, requires Python >= 3.11. Earlier releases: 1.2.1 (2025-11-21), 1.2.3 (2026-02-19), 1.2.4 (2026-03-05), 1.3.0 (2026-06-04). Its dependencies include `botorch[pymoo]>=0.18.1`, pandas, scipy, scikit-learn, plotly, sympy and ipywidgets — [PyPI ax-platform](https://pypi.org/project/ax-platform/)
- botorch 0.18.1, released 2026-06-08, MIT, requires Python >= 3.11, depends on `torch>=2.4`, gpytorch >= 1.15.2 and linear_operator. Its optional extra `pymoo` is used for mixed spaces — [PyPI botorch](https://pypi.org/project/botorch/)
- pymoo 0.6.2, released 2026-06-28, Apache-2.0, requires Python >= 3.10, classifiers 3.11 to 3.14. It ships a cp314 manylinux x86_64 wheel of 5.2 MB — [PyPI pymoo](https://pypi.org/project/pymoo/)
- optuna 5.1.0, released 2026-11-16, MIT (GitHub), requires Python >= 3.10, classifiers 3.12 to 3.15. Its dependencies are alembic, sqlalchemy, numpy, colorlog, tqdm and PyYAML (no torch in the core) — [PyPI optuna](https://pypi.org/project/optuna/)
- optuna-dashboard 0.21.0, released 2026-09-10, MIT, classifiers up to 3.13 (3.14 is not listed) — [PyPI optuna-dashboard](https://pypi.org/project/optuna-dashboard/)
- smt 2.15.1, released 2026-11-04, BSD-3-Clause. It ships a cp314 manylinux wheel of 11.6 MB. The separate package smt-optim 0.1.3 was released 2026-06-25 and requires Python >= 3.11 — [PyPI smt](https://pypi.org/project/smt/), [PyPI smt-optim](https://pypi.org/project/smt-optim/)
- nevergrad 1.0.12, last PyPI release 2025-04-23 (over 19 months old), MIT. The repository is still active: the latest commits on 2026-12-01 are "Vectorize NSGA-II non-dominated ranking (#1741)" and "Fix HypervolumeIndicator..." — [PyPI nevergrad](https://pypi.org/project/nevergrad/), [GitHub facebookresearch/nevergrad](https://github.com/facebookresearch/nevergrad)
- openmdao 3.45.2, released 2026-10-27, Apache-2.0, requires Python >= 3.10 — [PyPI openmdao](https://pypi.org/project/openmdao/)
- torch 2.15.0, released 2026-10-28. The PyPI cp314 linux x86_64 wheel is 539 MB. The CPU-only cp314 wheel from the PyTorch index (`download.pytorch.org/whl/cpu`, `torch-2.15.0+cpu-cp314-cp314-manylinux_2_28_x86_64.whl`) is 209.5 MB (Content-Length). Free-threaded cp314t wheels also exist — [PyPI torch](https://pypi.org/project/torch/), [PyTorch CPU index](https://download.pytorch.org/whl/cpu/torch/)
- GitHub activity on 2026-12-06 (last push, stars): meta/Ax 2026-12-04, 2855 (the repo moved from facebook/Ax); meta-pytorch/botorch 2026-12-04, 3669; the-dual-space/pymoo 2026-11-29, 3011 (moved from anyoptimization/pymoo); optuna/optuna 2026-11-29, 15155; optuna/optuna-dashboard 2026-12-05, 822; SMTorg/smt 2026-11-29, 930; OpenMDAO/OpenMDAO 2026-12-04, 829 — [GitHub API](https://api.github.com/repos/meta/Ax)

**Ax / BoTorch**
- Ax `choose_botorch_acqf_class` picks `qLogNoisyExpectedHypervolumeImprovement` for multi-objective problems "with <= 4 objectives" and `qLogNParEGO` "with > 4 objectives to prevent slow optimization" (`MIN_NUM_OBJECTIVES_PAREGO = 5`). It dispatches to `qLogProbabilityOfFeasibility` while no observed point meets all outcome constraints and objective thresholds. Four objectives is therefore the last count that gets qLogNEHVI — [Ax source, botorch_modular/utils.py](https://github.com/meta/Ax/blob/main/ax/generators/torch/botorch_modular/utils.py)
- The default generation strategy starts with a Sobol node and moves to "MBM" (Modular BoTorch Model). The initialisation budget defaults to 5 trials, at least max(1, budget // 2) of them observed. `initialization_random_seed` seeds the Sobol node — [Ax source, generation_strategy_dispatch.py](https://github.com/meta/Ax/blob/main/ax/api/utils/generation_strategy_dispatch.py)
- The Ax 1.x `Client` API offers the following methods:
  - `configure_experiment(parameters, parameter_constraints=...)`
  - `configure_optimization(objective, outcome_constraints=None)`. Multi-objective is a comma-separated string, e.g. `"-ne, qps"`. Constraints are strings such as `"qps >= 100"` or linear combinations; scalarised constraints cannot be relative.
  - `get_next_trials(max_trials, fixed_parameters=None)`, which returns {trial_index: parameters}.
  - `complete_trial(trial_index, raw_data=...)`, `mark_trial_failed` (the trial can be suggested again) and `mark_trial_abandoned`.
  - `attach_trial(parameters)`, to add evaluations made outside Ax.
  - `get_pareto_frontier()`, `predict(points)` and `compute_analyses()`.
  - `save_to_json_file` / `load_from_json_file` and `load_from_database(experiment_name, storage_config)`.
  - `Client(storage_config=..., random_seed=...)`.

  — [Ax API source, ax.api.client](https://ax.readthedocs.io/en/stable/_modules/ax/api/client.html)
- BoTorch's exact box decomposition is "only feasible ... for m<5 objectives (alpha=0.0)". The approximate decomposition drops hypercells whose share of the hypervolume is below `alpha` — [BoTorch source, box_decompositions/non_dominated.py](https://pytorch.org/botorch/api/_modules/botorch/utils/multi_objective/box_decompositions/non_dominated.html)
- One paper states that EHVI becomes "prohibitively computationally expensive" at 4 or more objectives because partitioning the non-dominated space takes long. Two papers give different BoTorch default alphas (1e-3 for M < 6 against 10^(M-8)), so check the installed version — [arXiv 2512.05825](https://arxiv.org/pdf/2512.05825)
- The BoTorch docs say the log variants (qLogNEHVI, qLogEHVI, qLogNParEGO) "offer improved numerics compared to older counterparts" such as qNEHVI — [BoTorch multi-objective docs](https://botorch.org/docs/multi_objective)
- The qNEHVI paper (Daulton et al., NeurIPS 2021) covers parallel BO of noisy objectives — [arXiv 2105.08195](https://arxiv.org/pdf/2105.08195)

**Optuna 5.x**
- v5.0.0 (2026-09-07) changes:
  - GPSampler is now a stable API.
  - New MC q-batch acquisition functions "account for running trials", for unconstrained and constrained problems, single- and multi-objective.
  - `trial.set_constraint()` replaces the per-sampler `constraints_func`.
  - TPESampler replaces NSGAIISampler as the default multi-objective sampler.
  - Trial timestamps in RDB and Journal storage are now in UTC, with no automatic conversion of existing data.
  - The `optuna.multi_objective` module was removed.

  — [Optuna releases](https://github.com/optuna/optuna/releases)
- v5.1.0 (2026-11-16) changes:
  - Adds Python 3.15 and drops 3.9.
  - GPSampler aligns constraint observations by name.
  - NSGAIIISampler accepts a list for `reference_points`.
  - `Study.optimize` propagates exceptions from the final parallel trials.

  — [Optuna releases](https://github.com/optuna/optuna/releases)
- GPSampler uses logEHVI for multi-objective problems and logCEHVI with constraints. Batch candidates are chosen by "sequential greedy selection" rather than joint optimisation. Discrete parameters use line search or exhaustive search per parameter, and continuous ones use L-BFGS-B. It "requires scipy and torch (the CPU version is sufficient)". Further notes:
  - `n_startup_trials` defaults to 10.
  - `deterministic_objective` fixes the noise variance at a minimum.
  - It sets the torch intra-op threads to 1; set `OMP_NUM_THREADS=1` before the import.
  - Conditional parameters fall back to the independent sampler.

  — [Optuna GPSampler docs](https://optuna.readthedocs.io/en/stable/reference/samplers/generated/optuna.samplers.GPSampler.html)

**pymoo**
- Ask/tell: `algorithm.ask()` returns the population to evaluate and `algorithm.tell(infills=pop)` takes it back. In the problem-independent form, the `Problem(n_var, n_obj, n_constr, xl, xu)` object holds only metadata. The user evaluates the population in their own loop, wraps the results with `StaticProblem(problem, F=F)` and calls `Evaluator().eval(static, pop)`; `NoTermination()` leaves the stop decision to the loop. Seeds are set with `algorithm.setup(..., seed=1)` — [pymoo usage docs](https://pymoo.org/algorithms/usage.html)
- Checkpointing works by saving the algorithm object with `dill.dump(algorithm, f)` and loading it with `dill.load(f)`. A run can also restart from saved X, F and G by passing them as `sampling=pop` to a new algorithm — [pymoo checkpoint docs](https://pymoo.org/misc/checkpoint.html)

**SMT**
- SMT provides Kriging-family surrogates (KRG, KPLS, KPLSK, GEKPLS, MGP, GPX, SGP), "Mixed Integer and hierarchical Surrogates", EGO, a mixture of experts and multi-fidelity Kriging. Multi-objective and constrained BO are not in SMT itself; they are in the separate package "smt-optim" ("multi-fidelity and multi-objective Bayesian optimization with or without constraint") — [SMT docs](https://smt.readthedocs.io/en/latest/)

### Inferences
- **Recommended core: Ax 1.3 (with BoTorch).** It is the only option checked that gives, out of the box, all of these together: qLogNEHVI at exactly 4 objectives, outcome constraints, mixed parameters, batch ask/tell (`get_next_trials(max_trials=k)`), handling of failed trials and JSON/SQL snapshots. The cost is torch. Install the CPU wheel from the PyTorch index (about 210 MB, not 539 MB) and pin `OMP_NUM_THREADS` so the surrogate fit does not compete with the FEA process pool.
- **Recommended fallback: Optuna GPSampler.** It covers most of the same problem with fewer dependencies outside torch, and its persistence, dashboard and failed-trial handling are simpler. Use it if Ax's large API and dependency set (pandas, sympy, ipywidgets, etc.) are unwelcome. Its batch is greedy rather than joint, which matters little at batch sizes of 2 to 4.
- **pymoo as a helper only.** Use NSGA-II/III or SMS-EMOA on a cheap surrogate or analytic pre-screen, and for Pareto, hypervolume and indicator utilities. On 15 to 20 min evaluations, an EA with populations of about 100 would need weeks.
- **Not chosen:**
  - SMT: no multi-objective BO in the core (it is in smt-optim, version 0.1.x, young).
  - Nevergrad: no PyPI release since April 2025, although the code is active.
  - OpenMDAO: a multidisciplinary design optimisation (MDO) framework for gradient-based coupled models. It adds a framework layer and no multi-objective BO engine for this use. That last point is my judgement; I did not check OpenMDAO features in detail this session.
- **Python 3.14:** pymoo, smt and torch 2.15 publish cp314 wheels. Ax and BoTorch are pure Python with requires-python >= 3.11, so they should install on 3.14, but neither declares a classifier. Optuna lists 3.12 to 3.15.

### Gaps
- No measured CPU time per qLogNEHVI generation for 4 objectives with a few hundred points on a laptop-class CPU was found. Run a timing spike on the LattePanda (expected range: seconds to a few minutes per batch; unverified).
- The official Ax multi-objective tutorial URL returned 404, so the default objective-threshold inference (when no thresholds are given) was not checked.
- Ax and BoTorch Python 3.14 support is not declared in classifiers. Their CI matrix was not checked.
- SMT mixed-integer docs page returned 404; kernel names (Gower, homoscedastic hypersphere) not confirmed this session.
- OpenMDAO multi-objective capability not researched in depth.

## Ask/tell with batch evaluation in a process pool; checkpoint and resume after a crash; reproducibility

### Takeaway
All three main candidates support an external evaluation loop: Ax with `get_next_trials` and `complete_trial`, Optuna with `study.ask()` and `study.tell()`, and pymoo with `ask()` and `tell()`. The clean pattern is an asynchronous loop: keep k trials running in the pool and ask for a new one each time one finishes. Durable resume comes from the optimiser's own storage (Ax SQL or JSON, Optuna RDB or Journal) plus the existing map cache. Seeds give reproducible initial designs, but BO runs with asynchronous completion order are not bit-reproducible.

### Cited Findings
- Ax: `get_next_trials` marks the trials RUNNING. `mark_trial_failed` lets a trial be suggested again and `mark_trial_abandoned` prevents it. `attach_trial` adds evaluations made outside Ax. `save_to_json_file` / `load_from_json_file` and `load_from_database(experiment_name, storage_config)` restore the client. `Client(random_seed=...)` seeds it — [Ax API source](https://ax.readthedocs.io/en/stable/_modules/ax/api/client.html)
- Ax's generation strategy takes `initialization_random_seed` for its Sobol initial points — [Ax source](https://github.com/meta/Ax/blob/main/ax/api/utils/generation_strategy_dispatch.py)
- Optuna GPSampler accounts for running trials through q-batch acquisition. With `n_jobs > 1`, `reseed_rng()` gives each copy of the sampler a different seed. The `seed` default is None (random) — [Optuna GPSampler docs](https://optuna.readthedocs.io/en/stable/reference/samplers/generated/optuna.samplers.GPSampler.html)
- Optuna stores studies in RDBStorage (SQLite, MySQL, PostgreSQL) or JournalStorage. v5.0 records trial timestamps in UTC and does not convert existing data — [Optuna releases](https://github.com/optuna/optuna/releases)
- pymoo resumes by loading a dill-saved algorithm (`dill.dump` after each `next()`), or by seeding a new run with the saved X, F and G as the initial population — [pymoo checkpoint docs](https://pymoo.org/misc/checkpoint.html)

### Inferences
- **Pattern for srmweb:**
  - The optimiser state lives in the job's own store: an Ax SQL store, a JSON snapshot written after every `complete_trial`, or an Optuna SQLite file beside `srmweb.db`.
  - Each trial carries a `trial_index` that is written into the evaluation record.
  - On restart, trials left RUNNING are either re-queued with the same parameters (the map cache keeps a re-run cheap if the map finished) or marked failed or abandoned.
  - This matches the bike search's existing JSONL resume and its "transient failure gets re-rated" rule.
- **Write the snapshot after each tell, atomically** (temp file then rename). A kill between the tell and the write then loses at most one result, and that result can be recovered from the evaluation store with `attach_trial` + `complete_trial`.
- **Infeasible designs:** record the constraint metrics (e.g. hot-spot margin, stress factor) as outcome constraints rather than dropping the design. Mark a trial failed only for a crash, not for an infeasible design, so the surrogate learns where the feasible boundary is.
- **Reproducibility:** fix the seed (Ax `random_seed`, Optuna sampler `seed`) and log the library versions in the run hash, as the bike search already does. Asynchronous completion order changes the history, so expect the same initial designs but not an identical optimiser path.

### Gaps
- No source was found for Ax JSON-snapshot behaviour under concurrent writes, or for its snapshot size after hundreds of trials.
- How Ax restores the generation strategy state (fitted model, Sobol position) from JSON was not verified against the docs.

## Live progress in a web UI: what to stream and how to show a 4-objective front

### Takeaway
Stream per-trial events: parameters, the 4 objectives, constraint values, feasibility and status. After each completed trial, also stream the non-dominated set and the hypervolume against a fixed reference point. The UI shows hypervolume against trial number, a parallel-coordinates plot of the Pareto set and a scatter-plot matrix (6 panels for 4 objectives), with the running candidates listed. Optuna Dashboard is the ready-made example; Ax offers analysis cards in Plotly rather than a live server.

### Cited Findings
- Optuna Dashboard is a "Real-time Web Dashboard for Optuna". It runs as `optuna-dashboard sqlite:///db.sqlite3` (it listens on localhost:8080), from a Docker image (SQLite, MySQL, PostgreSQL), in JupyterLab (`jupyterlab-optuna`) or in VS Code. A browser-only build (SQLite3 Wasm and Rust) shows "only a subset of features" — [optuna-dashboard GitHub](https://github.com/optuna/optuna-dashboard)
- Optuna 5.1 made `plot_pareto_front` faster and restored the infeasible-trial markers — [Optuna releases](https://github.com/optuna/optuna/releases)
- Ax `compute_analyses()` returns analysis cards (by default `OverviewAnalysis`). Plotly is an Ax dependency — [Ax API source](https://ax.readthedocs.io/en/stable/_modules/ax/api/client.html), [PyPI ax-platform](https://pypi.org/project/ax-platform/)
- A scatter-plot matrix shows m > 3 objectives but needs m(m-1)/2 plots (6 for m = 4). "No single visualisation technique" gives a complete picture — [Gao, Nie & Li 2019, arXiv 1903.01768](https://arxiv.org/pdf/1903.01768)
- Parallel coordinates are "not as straightforward as the scatter plot", and the order of the axes affects what a reader sees. A scatter-plot matrix scales to any dimension but shows only pairwise relations — [Li, Zhen & Yao, arXiv 1705.00368](https://arxiv.org/pdf/1705.00368)
- Surveys list parallel coordinate plots, pairwise scatter plots, heat maps and radar charts as the common many-objective views — [Survey on decision-support methods, arXiv 2311.11288](https://arxiv.org/pdf/2311.11288)

### Inferences
- **Reuse the existing srmweb job model.** A new job kind with steps queued/initial/optimising/saved can use the SSE already at `/api/jobs/{id}/events`. Add these event payloads:
  - `trial_started {index, params, source: sobol|bo}`
  - `trial_done {index, objectives[4], constraints, feasible, status, wall_s}`
  - `front {indices}`
  - `hv {n_trials, hv}`

  Compute hypervolume on the server with a fixed, recorded reference point (e.g. from the requirements). Normalise the objectives so the curve stays comparable across a resume.
- **Plotly views:**
  - `parcoords`: 4 objectives plus key design variables, with brushing.
  - `splom`: the 6 objective pairs, Pareto points highlighted and infeasible points greyed.
  - A line plot of hypervolume against the number of evaluations.
  - A table of running trials with elapsed time against the expected 10 to 20 min.

  Plotly has both chart types, so no new charting dependency is needed.
- **Optuna Dashboard:** run it beside the app only as an engineering view. Embedding it in the React app is not documented on the README page checked.

### Gaps
- Optuna Dashboard's exact chart list (hypervolume history, parallel coordinates) and any embeddable React component were not confirmed: the README page fetched does not list them.
- No public "Ax UI" live server was found. Ax output is notebook/analysis-card based (inferred from the API; not confirmed by a dedicated docs page).
