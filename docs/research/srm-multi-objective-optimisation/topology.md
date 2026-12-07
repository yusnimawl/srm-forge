# Topology optimisation of SRM and other reluctance machines (extends r6d §3)

Scope: is topology optimisation (TO: the solver decides where iron goes) worth building into srmcore (2D NGSolve/numpy Newton magnetostatics, rotating band mesh, Python) for the bike SRM, compared with parametric or spline shape optimisation? r6d §3 already lists Lee/Lee/Jang 2021 (spline poles), Zhang 2014 (level set, 4/2 rotor), Manninen 2019 and Abdalmagid 2023, and concludes "tune one chosen machine after R7, not part of the R7 spike". These notes add sources and numbers.

Reading depth legend: **[full]** full text read; **[abs]** abstract or record page only; **[snip]** search-result snippet only; **[ref]** only seen as a reference in another paper.

## Methods used for SRM/SynRM topology optimisation and results against a tuned design

### Takeaway
SRM-specific TO literature is thin and old-to-mid (Byun/Hahn density method ~2001, Zhang 2014 level set, Manninen 2019, McMaster ON/OFF work 2019–2023) and reports no clean "TO beats tuned parametric" numbers I could read; the best-documented gains are on SynRM and PM rotors (+14 to +20 % torque, ripple cut 2x to 10x), always measured against a fixed benchmark, not against a parametric optimum of the same machine.

### Cited Findings
- **Density method (SRM, early):** Byun and Hahn designed an SRM rotor by TO with the density method, objective a target energy-vs-angle profile, sensitivities by the mutual-energy method; claimed to find rotor shape and topology without prior layout. [snip] — [search result, J. Appl. Electromagn. (jae-2002-349)](https://www.scribd.com/document/598866699/jae-2002-349)
- **ON/OFF with adjoint sensitivities (SRM):** Sayed's 2019 McMaster PhD applies ON/OFF TO to the stator teeth of a 6/14 SRM using adjoint sensitivities with respect to material properties, to reduce RMS torque ripple; 2020 ITEC paper Sayed, Bakr, Bilgin, Emadi. [snip; thesis PDF blocked to automated fetch] — [Sayed 2019 thesis](https://macsphere.mcmaster.ca/handle/11375/24905)
- **Linesearch ON/OFF (SRM):** Abdalmagid, Bakr, Emadi, IEEE TTE 9(3):3849–3866, 2023, DOI 10.1109/TTE.2023.3245992. New linesearch-based ON/OFF replaces annealing-based ON/OFF and "converges faster"; compares generative optimisation (GO) and TO on a 6/14 SRM in two design domains. The record gives no ripple %, no evaluation counts, no times. [abs] — [KFUPM record](https://pure.kfupm.edu.sa/en/publications/a-linesearch-based-algorithm-for-topology-and-generative-optimiza/); thesis "Topology and Generative Optimization of SRMs for Torque Ripples and Radial Force Reduction" (2023) [snip; PDF blocked] — [McMaster](https://macsphere.mcmaster.ca/handle/11375/28407)
- **Topology problem setup (SRM):** Manninen et al., COMPUMAG 2019, DOI 10.1109/COMPUMAG45669.2019.9032826: 8/6 rotor, torque and mass criteria, three formulations; result sensitive to material definition and mesh density; rotor mass could not drop significantly without some loss of average torque; torque improved noticeably near the start and end of the stroke. No numbers on the record page. [abs] — [VTT record](https://cris.vtt.fi/en/publications/impact-of-topology-optimization-problem-setup-on-switched-relucta/)
- **False friend:** Davarpanah, Mohammadi, Kirtley (arXiv 2410.23954, "Topology Optimization in Three-Phase C-Core SRMs") is a stator/rotor tooth-count study (12/10, 12/14, 12/16; 82 mm OD, 0.17 mm gap, M19), not material-distribution TO; 12/14 gives +16.23 % mean torque at 5 A over a conventional design and is prototyped. [full] — [arXiv 2410.23954](https://arxiv.org/pdf/2410.23954)
- **Density + adjoint, nonlinear, SynRM (MERL 2026):** Das, Wang, Lin, CEFC 2026 (TR2026-079). RAMP interpolation for reluctivity, stiffness and centrifugal load; Newton–Raphson nonlinear magnetostatics with cubic-spline B-H; consistent adjoint for torque and ripple; global compliance constraint under centrifugal load f = ρ ω² r; 65 % volume-fraction cap. Result vs benchmark 4-pole 36-slot SynRM: **+14 % average torque, −3 % mass, ~10x lower torque ripple**. [full, 4 pages] — [MERL TR2026-079](https://www.merl.com/publications/docs/TR2026-079.pdf)
- **Density + adjoint, linear, SynRM (MERL 2025):** Das, Wang, Lin, IEEE Trans. Magn. 2025 (TR2025-164): "rotated filter projection" maps the rotor density onto rotated configurations of a static background mesh (no remesh, no sliding interface); exact adjoint for average torque and ripple, checked against central differences (Δh 1e-8); linear magnetostatics. Three stages: loose ripple (τavg 89.5 N·m, volume fraction 0.48, max torque deviation 9 %), tight ripple (88 N·m, 0.47, deviation < 1 %), Heaviside sharpening β 1→16 (**104.5 N·m, 0.466, deviation < 1 %**). 12 rotor angles 0–180° in 15° steps. [full] — [MERL TR2025-164](https://merl.com/publications/docs/TR2025-164.pdf)
- **NGnet (normalized Gaussian network) + evolutionary search:** Sato/Igarashi (Hokkaido) represent the material state by Gaussian basis functions whose weights are optimised (GA/CMA-ES), giving smooth shapes without checkerboards. IPM rotor: ripple roughly halved at unchanged average torque (IEEJ Trans. IA 135(3), 2015) [snip] — [J-STAGE](https://www.jstage.jst.go.jp/article/ieejias/135/3/135_291/_article/-char/en); SynRM rotor with average torque and iron loss (IEEE Trans. Magn. 2015) [snip] — [typeset](https://typeset.io/pdf/topology-optimization-of-synchronous-reluctance-motor-using-1anzwtmfpa.pdf); multi-material iron/magnet/air (IEEE Trans. Magn. 2015) [snip] — [typeset](https://typeset.io/pdf/multimaterial-topology-optimization-of-electric-machines-4037b933z5.pdf)
- **NGnet 2.5-D, multi-phase (Otomo, Igarashi, Sato et al., IEEE Trans. Magn. 58(9) 8205404, 2022, with AISIN):** CMA-ES over Gaussian weights, 16 bases per layer (σ 1.3 mm), 3 axial layers; 8-pole PM motor; optimised shapes give **~20 % more average torque at nearly unchanged magnet volume**, 2.5-D cuts ripple much more than 2-D (layer ripples cancel, like a skew). Waviness smoothed afterwards "with little impact" on torque. [full] — [HUSCAP](https://eprints.lib.hokudai.ac.jp/repo/huscap/all/86617/Full_paper_compumag2021_HUSCAP.pdf)
- **Level set / topological derivative (Gangl, Linz/Graz):** topological derivative for nonlinear magnetostatics; Gangl, Amstutz, Langer argue the ON/OFF sensitivity is not the correct topological sensitivity in nonlinear magnetostatics. [snip] — [arXiv 1312.4356](https://ar5iv.labs.arxiv.org/html/1312.4356), [arXiv 1811.08715](https://arxiv.org/pdf/1811.08715). Robust (min-max over material/operating uncertainty) TO with topological derivatives, two-material PMSM (Gangl, Komann, Krenn, Ulbrich 2025) [abs] — [arXiv 2504.05070](https://arxiv.org/abs/2504.05070). Multi-material TO under max temperature and stress constraints, PMSM (Gangl, Krenn, De Gersem, Appl. Math. Model. 2025, DOI 10.1016/j.apm.2025.116347): "significantly better" than reference, no numbers on record page [abs] — [arXiv 2504.12426](https://arxiv.org/abs/2504.12426)
- **Level set (SRM):** Zhang et al. 2014, 4/2 high-speed SRM rotor saliency shape raises static torque (already in r6d §3). — [XJTU](https://faculty.xjtu.edu.cn/youpeng.huangfu/zh_CN/lwcg/304986/content/16789.htm)
- **Spline/parametric shape (SRM):** Lee, Lee, Jang 2021, spline pole shapes in Maxwell + Simplorer set average torque and ripple under a current limit (r6d §3). — [KAIST](https://koasas.kaist.ac.kr/handle/10203/287230)

### Inferences
- For a **solid-salient SRM** the useful "topology" freedom is small: iron must form the poles and yoke; there are no flux barriers to discover, unlike SynRM. TO in SRMs has mostly produced pole-tip/pole-face detail (ripple, start/end-of-stroke torque) and lightening holes, which a spline pole profile plus a parametric hole pattern can also express. This is why Manninen found mass drops cost torque.
- The headline gains (+14 % to +20 % torque) are for SynRM/PM rotors against a single benchmark, so they do not transfer to an SRM whose main dimensions R7 already optimises. No source compared TO with a tuned parametric optimum of the same machine.

### Gaps
- No numbers from Abdalmagid 2023 or Sayed 2019 (McMaster repository refuses automated fetch; IEEE paywalled). The ripple reduction and evaluation counts for the only SRM ON/OFF method stay unknown.
- Manninen 2019 numbers (mesh sizes, torque/mass) not read (IEEE paywall).
- Korman et al. (Energies 2022, density-method SynRM settings review) returned HTTP 403; its settings-vs-compute-time numbers are not here.

## Sensitivity to mesh, problem setup, rotation and nonlinear B-H

### Takeaway
Results depend on mesh, material interpolation, initial value and constraint order; rotation needs many angles (12 to dozens) with a consistent filter at each, and nonlinear B-H needs the consistent adjoint of the Newton tangent; multi-stage continuation is needed to get a stable 0/1 design.

### Cited Findings
- Manninen 2019: geometry sensitive to mesh density and material definition; initial values also studied. [abs] — [VTT](https://cris.vtt.fi/en/publications/impact-of-topology-optimization-problem-setup-on-switched-relucta/)
- MERL 2025: the rotated filter projection keeps density filtering consistent at every rotation angle; brute-force neighbour search for the projection matrix grows quadratically with mesh size, an octree (TreeNSearch) gives over two orders of magnitude speed-up on the largest mesh; 12 angles over 180° (15° steps); torque within 1 % of COMSOL. [full] — [MERL TR2025-164](https://merl.com/publications/docs/TR2025-164.pdf)
- MERL 2026: with nonlinear B-H plus compliance, the optimiser **oscillates** between a torque-favourable layout (iron outward) and a stiffness-favourable one (iron inward); stabilised by staged continuation: ripple tightened at iteration 500, compliance at 1000, Heaviside projection at 1500. [full] — [MERL TR2026-079](https://www.merl.com/publications/docs/TR2026-079.pdf)
- Gangl/Amstutz/Langer: the ON/OFF "sensitivity" (change of reluctivity in one element) is not the topological derivative in the nonlinear case. [snip] — [arXiv 1312.4356](https://ar5iv.labs.arxiv.org/html/1312.4356)
- Otomo 2022 evaluates torque by the nodal force method over the stroke steps; ripple = (max − min)/mean. [full] — [HUSCAP](https://eprints.lib.hokudai.ac.jp/repo/huscap/all/86617/Full_paper_compumag2021_HUSCAP.pdf)

### Inferences
- srmcore's moving-band mesh re-triangulates only the band and keeps iron nodes fixed (`mesh/machine.py`), so a per-element density on the rotor can follow the rotor rigidly without MERL's projection step, but only if the rotor mesh is fine enough to resolve the design (the `screening` rotor mesh is graded for accuracy, not for a design field).
- An SRM torque-ripple objective needs the **drive** (current shape over the stroke, controller), not just a fixed current at many angles; static-current ripple objectives (as in all the TO papers above) can optimise the wrong thing for an SRM. Single-pulse/continuous-conduction strokes in `srmapp.drive` would have to be inside the loop or replaced by a fixed-current proxy.
- SRM ripple is strongly current- and saturation-dependent; a design tuned at one current will not hold over the 20 000 r/min envelope (the robust min-max of Gangl 2025 addresses exactly this, at extra cost).

### Gaps
- No source measured how many SRM stroke angles a TO needs; for SynRM 12 angles over 180° electrical were used.

## Manufacturability, cleanup to a laminate outline, and high-speed stress

### Takeaway
Density results need filtering plus Heaviside projection (or NGnet / level set from the start) and still need smoothing to CAD; thin bridges are the risk at high speed, and only a few papers add mechanics (compliance in MERL 2026, stress bounds in Gangl 2025 and a UTS SIMP study with p-norm stress aggregation).

### Cited Findings
- MERL 2025: Heaviside projection with sharpness raised 1 → 16 gives a discrete design with no intermediate densities; torque rose from 88 to 104.5 N·m in that last stage. [full] — [MERL TR2025-164](https://merl.com/publications/docs/TR2025-164.pdf)
- MERL 2026: compliance under centrifugal load (not stress) constraint; the optimiser "prefers thicker ribs". [full] — [MERL TR2026-079](https://www.merl.com/publications/docs/TR2026-079.pdf)
- A UTS SIMP study of a SynRM rotor uses structural compliance and stress constraints; stress constraints (one per element) are aggregated by a p-norm; prototype built and tested. [snip; numbers not read] — [UTS OPUS](https://opus.lib.uts.edu.au/rest/bitstreams/538df4c0-b44c-4380-8df0-02b66b66dc93/retrieve)
- Gangl, Krenn, De Gersem 2025: upper bound on mechanical stress plus max temperature inside a multi-material level-set TO. [abs] — [arXiv 2504.12426](https://arxiv.org/abs/2504.12426)
- Altair Flux magneto-mechanical example (free-shape, not density): von Mises limit 260 MPa = 80 % of M330-35A yield, plus volume and torque constraints. [snip] — [Altair Flux help](https://help.altair.com/flux/Flux/Help/english/UserGuide/English/topics/MagnetoMechanicalOptimization_Example.htm)
- Otomo 2022: NGnet shapes are wavy; smoothing the magnet/core surfaces had little effect on torque. [full] — [HUSCAP](https://eprints.lib.hokudai.ac.jp/repo/huscap/all/86617/Full_paper_compumag2021_HUSCAP.pdf)
- Free-form rotor cores for additive manufacturing (Garibaldi, Gerada, Ashcroft, Hague, J. Mech. Des. 141(7) 071401, 2019) and multi-barrier SynRM TO from random hollow circles (Lee, Jang, SMO 64:2213–2224, 2021). [ref, cited by MERL] — [MERL TR2026-079](https://www.merl.com/publications/docs/TR2026-079.pdf)

### Inferences
- At 20 000 r/min with 0.1 mm 10JNEX900 laser/EDM-cut laminations, any TO hole or bridge must pass `post.rotor_stress`, whose validity box covers only solid salient rotors with a root fillet (r6 sources §5). A TO rotor with holes falls outside that box (status `imported_iron` → `not_run`, which the search treats as a reject for `rotor_stress`). So a TO rotor needs a 2D elastic FE in the loop or after it; srmcore has no elastic solver in the library (the V6 FE is a test tool).
- Cut-edge degradation (`post.cut_edge`) penalises thin features: a narrow TO rib is mostly cut-edge band, raising its iron loss and lowering its permeability; TO papers above ignore this.
- The R2 DXF path already lets a hand-cleaned or spline outline enter the engine as imported iron, so a cleaned TO result could be checked without new engine code.

### Gaps
- No SRM TO paper with a stress or speed constraint was found.

## Compute cost, and whether adjoint gradients exist in NGSolve or must be coded

### Takeaway
Gradient TO needs ~10^2 to 2·10^3 iterations, each a nonlinear solve plus adjoint at every angle (12+); gradient-free NGnet/ON-OFF needs thousands of FE runs. NGSolve gives automatic shape derivatives (Gangl et al. 2021), but density/ON-OFF adjoints for torque on a rotating band would have to be coded in srmcore.

### Cited Findings
- MERL 2026 staging runs to and past iteration 1500 (constraint changes at 500, 1000, 1500). With 12 angles per iteration that is ≥ 18 000 nonlinear solves plus as many adjoint solves. No wall time is given. [full] — [MERL TR2026-079](https://www.merl.com/publications/docs/TR2026-079.pdf)
- Otomo 2022: CMA-ES population 5 × {4 + ⌊3 ln(2NL+1)⌋} per generation (N = 16 bases, L = 3 layers → 2NL+1 = 97 → 5 × 17 = 85 individuals per generation), each individual a full torque-over-stroke FE. Generation count and time not in the text read. [full] — [HUSCAP](https://eprints.lib.hokudai.ac.jp/repo/huscap/all/86617/Full_paper_compumag2021_HUSCAP.pdf)
- Abdalmagid 2023: linesearch ON/OFF "faster" than annealing ON/OFF; no counts in the record. [abs] — [KFUPM](https://pure.kfupm.edu.sa/en/publications/a-linesearch-based-algorithm-for-topology-and-generative-optimiza/)
- Gangl, Sturm, Neunteufel, Schöberl, "Fully and Semi-Automated Shape Differentiation in NGSolve", SMO 2021 (DOI 10.1007/s00158-020-02742-w): combines the Lagrangian approach with NGSolve's automatic differentiation for first- and second-order shape derivatives of PDE-constrained functionals, including nonlinear PDEs; examples from nonlinear elasticity to Maxwell; a 3D nonlinear magnetostatic electric-machine example (search snippet: Section 7.6, H(curl)). [abs + snip] — [arXiv 2004.06783](https://arxiv.org/abs/2004.06783)
- Gangl's talk slides cover shape optimisation in NGSolve and topology optimisation with NGSXFEM on a 3D motor. [snip] — [TU Dresden slides](https://wwwpub.zih.tu-dresden.de/~dipa615c/aanmpde12/talks/gangl-talk.pdf)
- Shape optimisation of an IPM motor under nonlinear magnetostatics, shape-Lagrangian sensitivity (Gangl, Langer, Laurain, Meftahi, Sturm, SIAM 2015). [snip] — [arXiv 1501.04752](https://arxiv.org/pdf/1501.04752)

### Inferences
- srmcore today: the Newton solve ends with the consistent tangent factorised, and `solvers.*.sensitivity(problem, a)` already reuses it for dA/di. An adjoint for dT/dρ_e is one more back-substitution with the transposed tangent per angle (the tangent is symmetric for a reluctivity law ν(B²)), plus ∂T/∂ρ_e and ∂R/∂ρ_e terms for Arkkio or virtual-work torque. This is a few hundred lines, not free, and srmcore's NGSolve path uses numpy element matrices rather than NGSolve symbolic forms, so NGSolve's automatic shape differentiation does **not** apply directly.
- Cost estimate on the LattePanda: a `screening` solve at 20 A takes 2.0–2.5 s cold. A density TO at 1000 iterations × 12 angles × (solve + adjoint, warm start maybe ~1.5 s) ≈ 5 h per current level for a 2D rotor-only design, before any drive or rating; a gradient-free NGnet run at ~85 individuals × ~100 generations × 12 angles ≈ 100 000 solves ≈ 2.5–3 days. Both are per machine, after R7 has fixed the main dimensions. (Own estimate from CLAUDE.md speed figures, not a source.)
- A parametric spline pole profile has ~4–10 variables, fits the existing Kriging/surrogate plan in r6d §2, needs no new adjoint, keeps the outline valid for `rotor_stress` and the generator's fillet rule, and is what the SRM literature (Lee 2021) mostly uses.

### Gaps
- No source gives wall-clock hours for an SRM TO run.
- Whether the NGSolve shape-differentiation code from Gangl 2021 is published as runnable notebooks was not confirmed.

## Open-source implementations

### Takeaway
No ready open-source motor TO code with a rotating machine was found; the nearest are NGSolve's shape-derivative framework (paper, code status unconfirmed), a FEniCS + MMA magnetostatic actuator TO (preprint), and a Zenodo snapshot of a gradient-based PMSM shape/parameter optimisation.

### Cited Findings
- FEniCS + Method of Moving Asymptotes Python codebase for magnetostatic TO of an actuator core (Tecumseh-sponsored; not a rotor). [snip] — [Cambridge Engage preprint](https://www.cambridge.org/engage/miir/article-details/6458c9331ca6101a45fb8511)
- Wiesheu et al. 2024 (arXiv 2402.19065): gradient-based rotor and stator optimisation of a PMSM with 2D nonlinear magnetostatics; code snapshot on Zenodo; parameter/shape, not density TO. [snip] — [arXiv 2402.19065](https://arxiv.org/html/2402.19065v1)
- NGSolve automated shape differentiation framework (Gangl et al. 2021). [abs] — [arXiv 2004.06783](https://arxiv.org/abs/2004.06783)
- MERL 2025/2026 papers mention no code release. [full] — [MERL TR2025-164](https://merl.com/publications/docs/TR2025-164.pdf)

### Inferences
- **Recommendation for this tool:** do not build TO now. For the bike SRM the levers are main dimensions (R7), pole arcs and a spline pole-tip/face profile (R9 ripple), and possibly a few parametric lightening holes checked by a 2D stress FE. Reasons: (1) SRM TO gains are unquantified in readable sources and Manninen found mass and torque trade directly; (2) TO needs a new adjoint (torque on the band), a drive-aware ripple objective, a stress FE and outline cleanup, none of which exist; (3) a TO rotor leaves the `rotor_stress` validity box at 20 000 r/min; (4) cost is hours to days per machine. Revisit only if a spline/parametric R9 study leaves a clear gap, and then start with an NGnet or spline-plus-holes parametrisation under the existing surrogate optimiser rather than density SIMP.

### Gaps
- GitHub search for "topology optimization motor magnetostatic" did not surface a maintained repository; a direct GitHub search was not done.
