# Multi-objective optimisation algorithms for expensive FE electric machine design (SRM tool)

Scope: algorithm family for srm-forge's search with four objectives (lower mass, higher torque, higher power, lower torque ripple), about 10 to 15 variables, one EM/loss evaluation of 10 to 20 min and one thermal rating of 4 to 6 h on the LattePanda (i5-1340P, 16 threads). Includes a check of `docs/r6d-optimisation-research.md` (R6d, 2026-11-06). Researched 2026-12-06. Many publisher PDFs (IEEE, MDPI mirrors, UTS OPUS, McMaster, Aberdeen, Preprints.org) refused automated fetches (403 or "unavailable"), so many SRM items below are abstract-only or search-snippet-only; this is marked on each item.

Budget arithmetic used below (inference from the stated costs, not a source): one 10 h night = 30 to 60 EM/loss evaluations, or 2 thermal ratings. "A few hundred" EM evaluations = 5 to 10 nights. The rating cannot be called inside a search loop of more than a handful of points.

## Q0. Check of docs/r6d-optimisation-research.md: what holds, what is outdated, what is missing

### Takeaway
The core recommendation (GP surrogate with qLogNEHVI, compute the cheap post-processing exactly, model only the FE outputs, keep a model-free SMS-EMOA arm and the funnel baseline) still holds and is, if anything, stronger now. The problem statement, costs, budget, objective count and spike plan are outdated: the doc assumes 2 objectives, ~2 min screening maps and 220 to 320 maps per night; the tool now has 4 wanted objectives, a 10 to 20 min EM/loss proxy (about 30 to 60 per night) and a 4 to 6 h rating, and it already ships a two-stage "loss-only search + rated finalists" path and the stack solve.

### Cited Findings
- Still holds: BoTorch now recommends the log variants (qLogNEHVI, qLogEHVI, qLogNParEGO) because they "offer improved numerics compared to older counterparts" — [BoTorch multi-objective docs](https://botorch.org/docs/multi_objective); the log-EI family covers EHVI and batch variants and is a NeurIPS 2023 spotlight — [Ament et al. 2023, arXiv 2310.20708](https://arxiv.org/abs/2310.20708).
- Still holds: qNEHVI handles noisy observations and reduces batch cost from exponential to polynomial in batch size q — [Daulton et al. 2021, NeurIPS](https://arxiv.org/pdf/2105.08195).
- Still holds: direct evolutionary search on FE needs thousands of evaluations in SRM work (Diao et al. 2020: 3993 FEM samples in 3 iterations against about 50 000 for direct GA; Tekgun 2022: 559 designs in 6 h 30 min against ≥ 3000 designs in 32 h 50 min) — as cited in `docs/r6d-optimisation-research.md` §2 (not re-read in this session).
- Still holds, and the tool already did it: "stack length after the map" (R6d §4 lever 1) is shipped as `turns.restack` and the bike stack solve (`SearchSettings.stack_solve`, srmapp 0.16.0) — `/home/server/srm-forge/CLAUDE.md`. The same trick is used in the literature: Rallabandi et al. 2020 change the stack length per design so every design gives the same 18 N·m target torque at 600 r/min, and keep current density fixed at 4 A/mm² for equal thermal performance — [Rallabandi, Han, Wu, Cramer, Ionel, Zhou, IEEE Trans. Ind. Appl. 2020, author manuscript, read in full](https://sparklab.engr.uky.edu/sites/spark/files/2020%20TransOnIAS%20UKSpark%20Optimal%20Design%20SRM_0.pdf).
- Outdated: R6d §5 owner decision 1 fixed two objectives (continuous and peak kW/kg) and used that to exclude NSGA-III — `docs/r6d-optimisation-research.md` §5. The new task asks for four objectives.
- Outdated: R6d's cost table (113 to 162 s `screening`, 694 to 928 s `full` per map; 222 to 318 maps per night) and the spike plan of about 60 to 80 h with 150 maps per arm per run — `docs/r6d-optimisation-research.md` §1, §6. At 10 to 20 min per EM/loss evaluation, 150 evaluations per arm is 25 to 50 h per arm per requirement set; the 8-run real spike would take about 8 to 17 nights instead of about 4.
- Outdated: R6d §6 item 4 assumes the continuous rating is post-processing and cheap ("R5's limits are post-processing, so the ranking should hold"). The shipped rating takes 3298 s on the 8/6 screening case and the user now quotes 4 to 6 h; the bike search already treats it as a separate stage (loss-only ranking, then the top `BikeSpec.finalists`, default 5, rated) — `/home/server/srm-forge/CLAUDE.md` ("Loss-only mode", "Rating speed-up").
- Outdated in fact, not in the doc: the 2026-12-03 iron-factor result says no winding of the two smoke finalists passes the full rated set (6/4 hot spot 9 to 22 K over, 8/6 no stroke at 6630 r/min) — `/home/server/srm-forge/CLAUDE.md`. So the thermal constraint is active and binding; a method that ignores it until the end can return an all-infeasible final set.

### Inferences
- Missing from R6d: (1) four objectives and objective reduction (Q4); (2) constraint handling for a binding, expensive thermal constraint (Q3); (3) the two-fidelity question EM proxy vs rating (Q2); (4) mixed categorical variables in the GP (pole set as a categorical kernel, not only a budget split); (5) torque-ripple definition and whether control angles are optimised per design; (6) MORBO, qNParEGO and HVKG as options; (7) a spike sized to the new cost (one arm per night is no longer possible at 150 evaluations).
- R6d's ranking B > C > D > A probably still holds at 4 objectives, with one change: at 30 to 60 evaluations per night the model-free SMS-EMOA arm D gets fewer than one "generation" equivalent per night and is unlikely to be competitive at the quick-mode budget; keep it only in the emulator replay, not in real nights.

### Gaps
- The doc's 2013–2024 sources were not re-read this session; numbers quoted from §2 are carried over.

## Q1. Which methods work best for 4 objectives, ~10–15 variables, a few hundred FE evaluations?

### Takeaway
Gaussian-process multi-objective Bayesian optimisation with a hypervolume acquisition (qLogNEHVI in BoTorch) is the best-supported choice at this budget and dimension; qNParEGO/qLogNParEGO is the cheaper scalarised fallback; MORBO is designed for much higher dimension (hundreds of variables) and is not needed at 10–15; NSGA-II/III and SMS-EMOA directly on FE need far more evaluations than a few hundred. Four objectives are fine for EHVI-type methods (shown up to 5).

### Cited Findings
- qNEHVI scales to 5 objectives with box decompositions and a single-sample-path approximation (qNEHVI-1); in the 5-objective experiment qNEHVI-1 beats qNParEGO and Sobol search, at 73.53 s (SEM 1.74 s) per candidate against 11.37 s for qNParEGO — [Daulton et al. 2021, arXiv 2105.08195](https://arxiv.org/pdf/2105.08195) (search snippet of the paper; the numbers come from the snippet).
- The same paper states earlier EHVI/HVI methods (DGEMO, TSEMO) do not consider 5-objective problems because of the super-polynomial cost of the hypervolume indicator; qNEHVI performs competitively with qEHVI and beats DGEMO, TS-TCH and qNParEGO across its benchmarks — [Daulton et al. 2021](https://arxiv.org/pdf/2105.08195) (snippet).
- Approximate box decompositions (Couckuyt et al.) are supported in BoTorch for hypervolume with more objectives — [BoTorch multi-objective docs](https://botorch.org/docs/multi_objective).
- MORBO (Daulton, Eriksson, Balandat, Bakshy, UAI 2022) runs local BO in several coordinated trust regions; it targets spaces where most MOBO methods "perform poorly on search spaces with more than a few dozen parameters"; its showcase is a 222-parameter vehicle design problem with order-of-magnitude sample-efficiency gains on the hardest high-dimensional problems — [arXiv 2109.10964](https://arxiv.org/abs/2109.10964v4), [PMLR 180](https://proceedings.mlr.press/v180/daulton22a.html) (abstract only).
- ParEGO uses a GP and EI on a random scalarisation; K-RVEA uses Kriging uncertainty plus adaptive reference vectors to balance convergence and diversity; K-RVEA was reported to beat ParEGO on several benchmarks — [Chugh et al. survey and related, search snippets](https://ore.exeter.ac.uk/repository/handle/10871/31730?show=full) (snippet only); medium-scale comparison including ParEGO, MOEA/D-EGO, K-RVEA — [arXiv 2002.03150](https://arxiv.org/pdf/2002.03150) (snippet only; no budget details read).
- Chugh et al. review 45 surrogate-assisted algorithms (2008–2016) and say the choice depends on the objective count, decision-space dimension and budget — [Chugh et al., Soft Computing 2019, record](https://ore.exeter.ac.uk/repository/handle/10871/31730?show=full) (record/snippet only).
- GP-based BO on a 2D-FEA machine design was 45 % faster than NSGA-II (wound-field synchronous machine slot design) — [Asef and Vagg, Sci. Rep. 2024](https://www.nature.com/articles/s41598-024-54965-2.pdf) (abstract via search snippet; R6d read the arXiv version in full).
- An LLM-guided BO workflow with a GP surrogate was used for PMSM e-bike machines to cut FEM evaluations — [Guesmia, ÉTS thesis](https://espace.etsmtl.ca/3889/1/GUESMIA_Mohammed_Abdeldjabar.pdf) (snippet only; year and numbers not confirmed).
- In SRM practice the dominant recent methods are still metaheuristics or Kriging/response-surface + NSGA-II/MOGA: e.g. multi-objective driving-training-based optimisation of an 8/6 SRM for light EVs (torque, ripple, efficiency; Pareto checked in Motor-CAD), Arab J Sci Eng 2025 — [Springer](https://link.springer.com/article/10.1007/s13369-025-10592-1) (snippet only); an EV SRM design coupling a Kriging model from Altair Flux with Simulink and NSGA-II, cited in a 2025 review — [Preprints.org 202505.0473](https://www.preprints.org/manuscript/202505.0473) (snippet only, full text 403); RSM + MOGA on SRM control factors — [IEEE 10342816](https://ieeexplore.ieee.org/document/10342816) (title only).
- Rallabandi et al. 2020 ran multi-objective DE over "hundreds of candidate designs" (7 variables for 12s8p and 6s10p, 11 for 12s26p) with fast current-profile estimation + transient FEA in Maxwell — [Rallabandi et al. 2020](https://sparklab.engr.uky.edu/sites/spark/files/2020%20TransOnIAS%20UKSpark%20Optimal%20Design%20SRM_0.pdf) (read in full; exact count not stated beyond "hundreds").

### Inferences
- 10–15 variables is inside the range where a global GP works (R6d already noted Kriging handles 9–10 with care); MORBO's trust regions add machinery that pays off at dozens to hundreds of variables. Keep MORBO as a fallback only if the GP fit is poor.
- The per-candidate acquisition cost (about 1 min for qNEHVI at 5 objectives) is negligible against 10–20 min per evaluation; there is no reason to prefer ParEGO for speed. qLogNParEGO stays useful as a robustness check and for large batches.
- Batch size: the 16 threads are already used inside one map/evaluation (process pool), so q = 1 or 2 sequential BO is natural; qLogNEHVI handles both.
- No SRM paper found reports hypervolume against evaluations for a GP-MOBO vs EA comparison; the tool's own spike must produce that number.

### Gaps
- No 2019–2026 SRM paper found that uses MOBO (qEHVI/qNEHVI) — search for "switched reluctance motor multi-objective Bayesian optimization" returned none.
- No published head-to-head at exactly 4 objectives and ~300 evaluations; K-RVEA vs qNEHVI at that budget not found.

## Q2. Multi-fidelity / cost-aware: cheap EM screen vs expensive thermal rating

### Takeaway
Use a two-stage scheme now (MOBO on the EM/loss proxy with a cheap thermal proxy as a modelled constraint, then rate a few finalists), which is what the bike search's loss-only mode already does; the principled upgrade is a decoupled / multi-fidelity acquisition (hypervolume knowledge gradient) that decides per step whether to spend 15 min on EM or 5 h on a rating, but there is no machine-design evidence for it yet.

### Cited Findings
- Hypervolume Knowledge Gradient (HVKG; Daulton, Balandat, Bakshy, ICML 2023) is a one-step lookahead acquisition that "naturally addresses decoupled, multi-fidelity, and standard multi-objective optimization settings in a unified Bayesian decision making framework"; BoTorch implements `qHypervolumeKnowledgeGradient` — [PMLR 202](https://proceedings.mlr.press/v202/daulton23a.html), [BoTorch source](https://botorch.readthedocs.io/en/stable/_modules/botorch/acquisition/multi_objective/hypervolume_knowledge_gradient.html) (abstract only).
- Multi-objective multi-fidelity EHVI variants exist, either in two steps or with a fidelity-related extra objective — [Irshad et al., arXiv 2112.13901](https://arxiv.org/abs/2112.13901v1) (abstract only); output-space entropy search for MF-MOBO — [arXiv 2011.01542](https://arxiv.org/pdf/2011.01542) (record only); review of multi-fidelity BO — [arXiv 2311.13050](https://arxiv.org/pdf/2311.13050) (snippet only).
- Constrained cost-aware multi-fidelity BO (CMFBO) warns that low-fidelity sources often misrepresent the high-fidelity constraints — [arXiv 2503.01126](https://arxiv.org/html/2503.01126v2) (snippet only).
- Cheap/expensive split: modelling only the FE outputs and evaluating closed-form objectives directly gives large data-efficiency gains on a PMSM — Loka et al. 2024, as cited in `docs/r6d-optimisation-research.md` (abstract only there).
- A machine-design multi-fidelity example: reluctance network as low fidelity, FEM as high fidelity, two phases, gradient-based (not BO) — [Ahn and Min, IEEE Access 2022](https://doaj.org/article/d59a20ef89f7410da918c3bf53cdea78) (snippet only).
- Rallabandi et al. 2020 handle the thermal side with a fixed current density of 4 A/mm² instead of a thermal model in the loop — [Rallabandi et al. 2020](https://sparklab.engr.uky.edu/sites/spark/files/2020%20TransOnIAS%20UKSpark%20Optimal%20Design%20SRM_0.pdf).
- The tool already has: `BikeSpec.loss_only` (rank by EM peak kW/kg, continuous-loss heat proxy as a tie-break, no rating), then the top `finalists` (default 5, 1 to 10) per (ratio, cooling) rated through `srmapp.case.evaluate_design` — `/home/server/srm-forge/CLAUDE.md`.

### Inferences
- The CMFBO warning applies directly: today's heat proxy is a tie-break only, and the 2026-12-03 result (no smoke finalist passes the rated set) shows the proxy does not predict rated feasibility well enough. Recommendation: make the continuous-loss heat proxy (W/kg, or better a "loss per cooled area") an explicit GP-modelled outcome constraint whose threshold is calibrated against the few rated finalists, and refit the threshold after each night's ratings (a manual two-fidelity loop).
- With 2 ratings per night, a full HVKG decoupled scheme has almost no rated data to learn the fidelity correlation; it becomes sensible only after tens of ratings exist. Do not build it first.

### Gaps
- No electric-machine paper found that uses decoupled or multi-fidelity MOBO with a thermal model as the expensive fidelity.
- FlexiBO (cost-weighted hypervolume improvement per objective, reported 4.8 to 12.4 % lower hypervolume error at equal budget) appeared in a search snippet without a verified URL; not cited.

## Q3. Mixed discrete-continuous variables and hard constraints

### Takeaway
Treat the pole set as a categorical variable (BoTorch mixed GP or separate GPs per pole set), keep turns and paths out of the optimiser (exact enumeration after the map, as the tool already does), and model hard constraints as GP outcomes in the acquisition (feasibility-weighted hypervolume), with cheap closed-form limits (rotor stress, bending, frequency, length) applied before any FE call.

### Cited Findings
- BoTorch's `optimize_with_nsgaii` utility "provides better handling of mixed continuous/discrete search spaces compared to post-hoc rounding"; its constraints are parameter-space, not outcome-space — [BoTorch source](https://botorch.readthedocs.io/en/latest/_modules/botorch/utils/multi_objective/optimize.html) (snippet only).
- BoTorch outcome constraints are functions with c_i(x) ≥ 0; constrained qNEHVI is used with a running feasible hypervolume metric — [BoTorch test functions docs](https://botorch.readthedocs.io/en/latest/test_functions.html) (snippet only).
- Mixed-categorical MOBO for expensive aeronautical problems: relax integer and categorical inputs to a bounded real space, a GP per objective and constraint, an EA to approximate the Pareto front — [arXiv 2504.09930](https://arxiv.org/pdf/2504.09930) (abstract only).
- BoFire (built on BoTorch-style BO) supports mixed continuous, discrete and categorical spaces, black-box output constraints and multi-objective strategies — [BoFire repository](https://github.com/rmisener/bofire) (README snippet only).
- Turns are left out of FEM by exact rescaling in the literature (Lei et al. 2017) and in the tool (`turns.rescale_turns`, `turns.choose_turns`) — `docs/r6d-optimisation-research.md` §4, `/home/server/srm-forge/CLAUDE.md`.
- The tool's hard limits (`srmapp.limits`: rotor stress, iron frequency, length, bending, bearing speed; gap closure after rating) are closed-form and already prune before evaluation (`SearchResult.limit_rejected`) — `/home/server/srm-forge/CLAUDE.md`.

### Inferences
- Pole sets: with 4 to 5 sets and ~300 evaluations, one GP per pole set (60–80 points each) is simple and matches the existing round-robin shortlist; a shared mixed kernel helps only if sets share trends. Start with one GP per set and a shared hypervolume across sets.
- Failed evaluations (`MapFailed`, mesh rejection, no stroke) should be a GP classifier or a feasibility outcome, as R6d §6 item 6 already said; still valid.
- Closed-form limits should be input-space constraints of the acquisition optimiser (never propose a design that fails them), not learned outcomes.

### Gaps
- Did not verify the current BoTorch API name for a mixed categorical GP (e.g. `MixedSingleTaskGP`) in the docs this session.

## Q4. Are torque and power redundant? Objective reduction and ripple measurement

### Takeaway
For a fixed speed range, peak torque below base speed and peak power at base speed are the same objective (P = T·ω_base); power is a separate objective only if it is the power at top speed (voltage-limited region). With the stack solved to a target, mass, torque and power collapse further. SRM papers usually reduce to 2 or 3 objectives (mass or volume vs loss/efficiency, torque density, ripple) and often evaluate ripple without optimising it; a meaningful ripple objective needs the control angles (turn-on/off, or a TSF) solved per design.

### Cited Findings
- Rallabandi et al. 2020 fix torque (18 N·m at 600 r/min) by adjusting stack length and use two objectives, total EM loss and total active mass; torque ripple, radial force, VA rating and saliency are evaluated, not optimised. Pareto designs of the 12s26p show 20 to 40 % ripple; "Further reduction of the torque ripple needs to include the turn-on angle and turn-off angle (or dwell angle) as independent variables, and involve sophisticated control methods in the optimization process." Pareto range about 1.25 (loss) and 1.7 (mass) max/min — [Rallabandi et al. 2020](https://sparklab.engr.uky.edu/sites/spark/files/2020%20TransOnIAS%20UKSpark%20Optimal%20Design%20SRM_0.pdf) (read in full).
- The same paper cites earlier work where turn-on/turn-off angles were optimised by a multi-objective GA per design to maximise average torque and minimise ripple — [Rallabandi et al. 2020, ref. 11](https://sparklab.engr.uky.edu/sites/spark/files/2020%20TransOnIAS%20UKSpark%20Optimal%20Design%20SRM_0.pdf).
- Co-optimisation of SRM design and control over the whole operating envelope, reporting ripple and efficiency — [Burress/Tolbert, CURENT 2024 industry conference paper](https://curent.utk.edu/2024IndustryConference/papers/Conference_PE_23.pdf) (snippet only).
- Angle-only optimisation objectives in an IET paper: maximise average torque, maximise average torque over RMS phase current, minimise the RMS value of net torque ripple — search snippet, source paper not opened (one of the results in the "ripple definition" search) — treat as unverified.
- Other SRM objective sets: average torque, efficiency, ripple (8/6 light EV, 2025) — [Springer 2025](https://link.springer.com/article/10.1007/s13369-025-10592-1) (snippet); output torque, ripple, normalised phase current with current density as a constraint (six-phase SRM, 2022) — [MDPI Appl. Sci. 12(17) 8801](https://www.mdpi.com/2076-3417/12/17/8801) (snippet).
- The tool today measures ripple only in the run report: `srmapp.report.torque_ripple` gives "Torque ripple at base speed ... (peak to peak over mean)" — `/home/server/srm-forge/src/srmapp/report.py` lines 39 and 103–105. It is not in the search objectives.

### Inferences
- Recommended objective reduction for the tool: keep the stack solve (torque target is a constraint, not an objective), then optimise (1) peak kW/kg (covers mass and torque/power at base speed), (2) a top-speed power or continuous kW/kg term only if the speed range is a design choice, (3) ripple. That is 2 to 3 objectives, which matches R6d's 2-objective choice plus ripple; going to a full 4 adds a nearly redundant axis and dilutes the hypervolume.
- Ripple must be defined in the spec before any run: peak-to-peak over mean at the rated point (base speed, rated torque) with the tool's own stroke search (single-pulse/continuous-conduction strokes from `drive.envelope`), not at fixed angles. Ripple from a copper-minimising stroke is a pessimistic figure for a machine that will run a TSF; R9 (ripple optimisation) and srmsil's TSF controller could give a control-optimised figure later, but at extra cost per evaluation.
- Ripple is cheap post-processing from the existing map plus stroke (no new FE), so adding it as an objective costs no evaluations.

### Gaps
- No 2019–2026 SRM source found that quantifies the correlation between torque density and power density objectives for a fixed speed range; the redundancy argument above is physics, not a citation.
- The (Tmax − Tmin)/Tavg formula was not found stated in an opened source this session (the tool's own report uses it).

## Q5. Reported evaluation counts and hypervolume results (SRM/PM, 2019–2026)

### Takeaway
SRM papers report hundreds to thousands of FE designs per optimisation and almost never report hypervolume; the BO literature reports hypervolume but on benchmarks. No direct number exists for GP-MOBO on an SRM.

### Cited Findings
- Diao et al. 2020 (segmented-rotor SRM, 10 variables): 3993 FEM samples in 3 iterations vs about 50 000 for direct GA; torque +41.9 %, ripple −65.9 % — `docs/r6d-optimisation-research.md` §2 (accepted version read in full there).
- Tekgun et al. 2022 (24/16 SRM, 6 variables, 3 objectives): 559 designs in 6 h 30 min vs ≥ 3000 designs in 32 h 50 min — `docs/r6d-optimisation-research.md` §2 (abstract only).
- Rallabandi et al. 2020 (outer-rotor SRMs, 7 and 11 variables, 2 objectives): "hundreds of candidate designs" with multi-objective DE — [Rallabandi et al. 2020](https://sparklab.engr.uky.edu/sites/spark/files/2020%20TransOnIAS%20UKSpark%20Optimal%20Design%20SRM_0.pdf).
- Asef and Vagg 2024: GP-BO 45 % faster than NSGA-II on a 2D-FEA machine problem — [Sci. Rep. 2024](https://www.nature.com/articles/s41598-024-54965-2.pdf) (abstract).
- qNEHVI vs qNParEGO at 5 objectives: qNEHVI better hypervolume; 73.53 s vs 11.37 s per candidate — [Daulton et al. 2021](https://arxiv.org/pdf/2105.08195) (snippet).

### Inferences
- At 30–60 EM evaluations per night, the tool's budget (a few hundred over 5–10 nights) is below every SRM EA study found and comparable only to the surrogate-assisted ones. That supports GP-MOBO as the primary arm and argues against plain NSGA-II/III or SMS-EMOA on FE.
- Suggested spike resize: GP-qLogNEHVI vs the funnel baseline only in real nights (e.g. 60 evaluations each, 1 to 2 nights per arm), with SMS-EMOA and NSGA-II only in the emulator replay R6d §6 already describes.

### Gaps
- No 2019–2026 SRM or PM machine paper found with a hypervolume-vs-evaluations curve.
- Full texts of the 2025 SRM review (Preprints.org) and the Aberdeen "Intelligent optimisation of SRM" review (Energies) returned 403; their evaluation tables are unread.
