# SRM geometry and pole-shape optimisation: torque ripple, average torque, mass

Scope note: this extends §3 of `docs/r6d-optimisation-research.md` (Lee/Lee/Jang 2021 splines, Zhang 2014 level set, Manninen 2019 topology optimisation, Abdalmagid 2023 ON/OFF). Reading depth: almost every publisher full text (IEEE, MDPI, Springer, ResearchGate, DOAJ) returned 403 or redirect loops to the fetch tool in this session. **Every finding below is abstract-, snippet- or search-summary level unless marked otherwise.** Numbers come from abstracts and result-table snippets that the search tool quoted; treat them as unverified against the full text.

## Which shape features reduce ripple, by how much, and at what torque cost?

### Takeaway
Published shape changes cut static/simulated torque ripple by roughly 7 % to 77 % relative to a baseline, usually with a small (around 0 to 2 %) average-torque change when the feature acts near the pole tips, and a clear torque loss when the feature lowers the aligned inductance (gap opening, barriers). The numbers are not comparable across papers: baselines, current levels and ripple definitions differ, and most are small low-power machines.

### Cited Findings
- Pole arc ratios (stator and rotor pole embrace) are the first-order ripple and torque variables; Abunike, Okoro and Aphale (Energies 2022, 15(16) 6086) treat stator and rotor pole embrace plus yoke thickness as design variables in a multi-objective problem (average torque, efficiency, ripple) with genetic-aggregation response surfaces and NSGA-II; they state the embrace coefficients "strongly influence" torque and ripple. Abstract only; no numbers retrieved — [MDPI Energies 15/16/6086](https://www.mdpi.com/1996-1073/15/16/6086)
- Earlier pole-arc-only studies vary the arcs inside the limits that keep self-starting and avoid negative torque (the Lawrenson feasible triangle) — cited inside the same search summary of [Abunike et al. 2022](https://www.mdpi.com/1996-1073/15/16/6086)
- An "optimum geometry" study reports the optimal design raises average torque about 2 % and cuts torque ripple about 24 % (snippet; paper is an older IEEE paper, pre-2015) — [Optimum geometry for torque ripple minimization of SRMs (ResearchGate)](https://www.researchgate.net/publication/3269968_Optimum_geometry_for_torque_ripple_minimization_of_switched_reluctance_motors)
- New pole-tip shapes: ripple down 24.1 % in a short-pitched SRM at 10 A and 22.6 % in a fully pitched SRM at 5.59 A (pre-2015, Electric Power Systems Research) — [ScienceDirect S037877960400224X](https://www.sciencedirect.com/science/article/abs/pii/S037877960400224X); [IEEE 1044065](https://ieeexplore.ieee.org/document/1044065/)
- Optimising the air-gap profile and pole shoe reduced ripple to 23 % of its pre-optimisation value (about a 77 % cut) — "Pole-Shape Optimization of a Switched-Reluctance Motor for Torque Ripple Reduction" (IEEE, 2007; pre-2015) — [ResearchGate 224690625](https://www.researchgate.net/publication/224690625_Pole-Shape_Optimization_of_a_Switched-Reluctance_Motor_for_Torque_Ripple_Reduction)
- A 2025 design-choice study reports design alone cut ripple by 7 % and flattened the torque waveform (snippet) — [Performance Improvement of SRMs Through Appropriate Design Choices (ResearchGate)](https://www.researchgate.net/publication/391319368_Performance_Improvement_of_Switched_Reluctance_Machines_Through_Appropriate_Design_Choices)
- Non-uniform air gap is described as the most widely used ripple-reduction geometry method; side notches on the rotor pole also lower ripple — [Lukman and Ahn, Machines 2021 (ProQuest record)](https://www.proquest.com/docview/2612792649)
- Lukman and Ahn (Machines 2021, 9(12) 348; 12/8, 3-phase): a smooth arc-shaped cut on the rotor pole face (mirrored so the motor runs both ways) plus one hole in each non-uniform region to keep the gap-region saturation. Ripple 114.39 % (conventional) → 95.04 % (non-uniform gap only) → 92.97 % (gap plus hole); average torque 0.24 → 0.25 N·m. Note: a tiny actuator-class machine, and ripple stays near 100 % (peak-to-peak over mean), i.e. about a 19 % relative cut — [MDPI Machines 9/12/348](https://www2.mdpi.com/2075-1702/9/12/348); [DOAJ record](https://doaj.org/article/54fb3caf4dd4423ea457cd131cb33dc7)
- Mechanism: narrowing the gap as the rotor overlaps the stator flattens the inductance rise near alignment, reducing the torque dip at commutation — [KoreaScience JAKO201401671903015](https://koreascience.kr/article/JAKO201401671903015.pub)
- Trade-off in a high-speed SRM study: an altered (non-uniform) air gap cut ripple substantially but gave "disappointing" average torque; stator pole taper gave higher average torque, while the altered gap gave lower ripple — [Saranya, UPT Timișoara (PDF)](https://dspace.upt.ro/jspui/bitstream/123456789/7243/1/BUPT_ART_Saranya_f.pdf)
- Holes near the pole surface for ripple also appear in a 2020 automotive shift-by-wire 3-phase SRM design (Energies 13(9) 2329) — [MDPI Energies 13/9/2329](https://mdpi.com/1996-1073/13/9/2329)
- B-spline rotor boundary (Faezian, Darabi, Sargolzaei, COMPEL 2021): control points around the rotor are the design variables; the conventional rotor's torque profile deviates 40 % from the desired profile, the B-spline rotor about 17 % — search summary of [x-mol 1361504194478247936](https://www.x-mol.com/paper/1361504194478247936)
- Spline-based pole shape of both rotor and stator with stator-fitted coil representation (Structural and Multidisciplinary Optimization, DOI 10.1007/s00158-021-02897-0; most likely the Lee/Lee/Jang 2021 work already in R6d §3); numbers not retrieved (Springer login redirect) — [Springer s00158-021-02897-0](https://link.springer.com/10.1007/s00158-021-02897-0)
- B-spline shape optimisation of a 4/2 SRM rotor, prototype agreed with analysis (thesis, year not shown) — [Shahrood University thesis TK901](https://shahroodut.ac.ir/en/thesis/thesis.php?thid=TK901); spline nodes for notch design with conforming coils (KAIST MSc 2017) — [KAIST 10203/243510](https://dspace.kaist.ac.kr/handle/10203/243510)
- Flux barriers in the rotor pole: more barriers lower the maximum (aligned) inductance and hence average torque; the shape of the inductance transition sets the ripple — [US patent 11909264](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/11909264); multiple barriers work better than one but cost more to make — [US patent 9312733](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/9312733)
- A ripple-reduction review collects these methods — [Torque ripple reduction in SRMs: a review (ResearchGate 348407711)](https://www.researchgate.net/publication/348407711_Torque_ripple_reduction_in_switched_reluctance_motors_-A_review)

### Inferences
- Ranking by evidence: pole arcs (and taper) move both torque and ripple and are cheap to parameterise; tip/face shaping (non-uniform gap, notches, shoes, splines) mainly moves ripple at a few-percent torque cost; barriers and holes inside the pole cost aligned inductance, so average torque, unless placed only in the overlap region (Lukman and Ahn).
- The large percentages (77 %) come from small, low-saturation machines at one current. For a 30 kW, heavily saturated bike motor running single-pulse/continuous conduction at high speed, static-ripple gains from tip shaping will likely be much smaller at peak current, because saturation of the tips dominates there. This is inference, not a cited result.
- srmcore already covers pole arcs, tapers, yoke thicknesses and root fillets parametrically; notches, non-uniform gap, shoes and splines need the DXF import path (R2), which already exists.

### Gaps
- No full text read for any paper, so ripple definitions (peak-to-peak/mean vs. RMS), current levels and FE evaluation counts are unknown for nearly all items.
- Lee/Lee/Jang 2021 numbers (torque, ripple under the current limit) could not be retrieved (KAIST page "Loading…", Springer login).
- No found paper reports pole-shape ripple results for a 20 krpm, ~30 kW, high-saturation SRM.
- Skewed/stepped-skew SRM stacks: not found in this session's searches.

## Geometry vs control: how much ripple should control take, and how to score ripple?

### Takeaway
Control (torque-sharing functions, current profiling, PSO-optimised current shapes) is the standard ripple tool at low and medium speed; geometry is what is left at high speed where current cannot be shaped. Co-optimisation of geometry and control is described as uncommon; the main recent framework (Burress, UTK 2023) scores ripple across the torque-speed envelope with optimised control rather than at one static current. No quantitative split was retrieved.

### Cited Findings
- Burress (PhD, Univ. of Tennessee, 2023, "Multiple Objective Co-Optimization of SRM Design and Control"): co-optimisation of design and control is uncommon in the literature; a multi-stage framework uses FEA-derived transient simulators; PSO sets current profiles at low-to-moderate speed, other methods set control across the full torque-speed range under voltage and current limits; designs are down-selected at zero and maximum speed; final choice by a fitness function weighting ripple, efficiency and others; built and tested, simulation and test agreed. No numbers on the abstract page — [TRACE utk_graddiss/8083](https://trace.tennessee.edu/utk_graddiss/8083)
- Ferková and Bober study how rotor shape changes efficiency and ripple when the motor runs under optimised TSF control (search summary only) — [MDPI Machines 11/6/613](https://www.mdpi.com/2075-1702/11/6/613)
- Zhang (IIT) pairs a magnetic equivalent circuit with joint optimisation of geometric and control parameters for average torque, ripple, efficiency and acoustic noise (search summary only) — [IIT repository](https://repository.iit.edu/islandora/search/dc.creator%3A%22Zhang%2C%5C%20Ziyan%22)
- Xia (McMaster PhD 2020) covers ripple reduction by both geometry and control (TSF) — [MacSphere Xia 2020](https://macsphere.mcmaster.ca/bitstream/11375/26094/2/Xia_Zekun_2020Dec_Phd.pdf)
- Robust commutation functions designed by convex optimisation tolerate rotor-tooth manufacturing variation (ECC 2024) — [arXiv 2402.01216](https://arxiv.org/html/2402.01216v2)
- One source states that control can only partly compensate ripple that is mainly caused by the design (search summary) — cited in the result set of [Lukman and Ahn 2021 (ProQuest)](https://www.proquest.com/docview/2612792649) / patents list; attribution to a specific source not confirmed
- TSF current-reference generation from an objective with constraints is patented — [US 10637386B2](https://patents.google.com/patent/US10637386)

### Inferences
- For the bike motor (top speed 20 000 rpm, single pulse/continuous conduction over most of the range per CLAUDE.md), current shaping is unavailable at high speed, so ripple there is a geometry plus firing-angle problem. Ripple should therefore be scored on the drive envelope's simulated strokes (srmapp already computes them) at a few rated operating points (e.g. peak torque at base speed with TSF/hysteresis, and single pulse at top speed), not on the static T(θ, I) at one current.
- Scoring static ripple at constant current overstates what geometry must do at low speed, where the R8a TSF controllers can flatten torque.

### Gaps
- No paper found that quantifies "fraction of ripple removed by geometry vs control" for the same machine.
- Burress's numeric results (ripple, efficiency, evaluation count) are in the full PDF, not retrieved.

## Mass reduction: yoke shaping and rotor holes; effect on torque and on rotor stress

### Takeaway
Rotor cut-outs and holes are used for mass (and stress) reduction; they lower aligned inductance and torque if they sit in the flux path. Topology optimisation (Manninen 2019, R6d) found rotor mass could not drop much without torque loss. At high speed the holes can instead be placed to cut centrifugal peak stress, with torque loss capped (one patent: at most 10 %).

### Cited Findings
- Rotor cut-outs designed to reduce motor weight in an SRM for a light-sport aircraft (McMaster MASc 2022) — [Abdollahi 2022 thesis](https://macsphere.mcmaster.ca/bitstream/11375/27753/2/Abdollahi_MohammadEhsan_2022August_MASc.pdf)
- Closed hole on each rotor pole centreline, position/size/shape from a peak-stress optimisation, to reduce centrifugal peak stress; torque loss from the holes not to exceed 10 % of the no-hole torque — [US patent 9246363](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/9246363)
- High-speed SRM rotor stress is driven mainly by centripetal radial forces plus normal EM forces; tangential stress peaks near the shaft (bore); shorter rotors raise the natural frequency — [Besharati, PEMD 2014 (Warwick)](https://warwick.ac.uk/fac/sci/eng/research/grouplist/electricalpower/vesi/publications/pemd2014-maede_besharati.pdf); [Besharati thesis 2017 (Newcastle)](https://dspace.ncl.ac.uk/jspui/bitstream/10443/3878/1/Besharati%2C%20M%202017.pdf)
- Design considerations for SRMs at high surface speed and high load, including machines above 20 000 rpm — [Fairall PhD 2017 (McMaster)](https://macsphere.mcmaster.ca/handle/11375/22047)
- At very high speed, core retention needs an interference fit, which adds rotor stress — [OSTI 1601136](https://www.osti.gov/pages/servlets/purl/1601136)
- Topology optimisation of an 8/6 rotor: rotor mass could not drop much without torque loss; result depends on material definition and mesh — [Manninen et al. 2019 (VTT)](https://cris.vtt.fi/en/publications/impact-of-topology-optimization-problem-setup-on-switched-relucta/) (already in R6d §3)

### Inferences
- A hole at the pole centreline near the root sits in the main flux path at alignment; a hole in the rotor yoke between poles (low flux) is the more likely mass win, and also lowers bore hoop stress by reducing rotating mass, but it changes the srmcore rotor-stress model's validity box (imported iron reads `not_run` for stress), so it would need the 2D elastic FE used for gate V6.
- Yoke thickness is already a variable; yoke trimming trades mass against saturation and (for the stator) against vibration/noise. No cited numbers found.

### Gaps
- No 2015–2026 paper found giving % mass vs % torque for rotor holes in a radial SRM.
- No found data on yoke-shaping mass gains in SRMs.

## Parameterisations that stay manufacturable as laminations

### Takeaway
Optimisers use either a few named features (arcs, taper, notch depth/width, gap profile radius, hole position/size) or spline control points on the pole boundary; free-form topology methods need post-smoothing. No source retrieved states minimum feature sizes for laser or wire-EDM cut SRM laminations.

### Cited Findings
- B-spline control points around the rotor as design variables — [Faezian et al., COMPEL 2021 (x-mol)](https://www.x-mol.com/paper/1361504194478247936)
- Spline pole shape with stator-fitted coil representation (keeps the coil consistent as the stator pole moves) — [SMO 2021, s00158-021-02897-0](https://link.springer.com/10.1007/s00158-021-02897-0); spline nodes for notches with conforming coils — [KAIST MSc 2017](https://dspace.kaist.ac.kr/handle/10203/243510)
- Smooth arc cut mirrored on each pole so both rotation directions are kept — [Lukman and Ahn 2021](https://www2.mdpi.com/2075-1702/9/12/348)
- Topology optimisation results depend on the material definition and mesh (so raw outputs are not directly manufacturable) — [Manninen et al. 2019](https://cris.vtt.fi/en/publications/impact-of-topology-optimization-problem-setup-on-switched-relucta/)
- Multiple flux barriers are more expensive to manufacture than one — [US 9312733](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/9312733)

### Inferences
- srmcore's existing minimum web width rule, max(1 mm, 2 x lamination thickness), plus the cut-edge band model (R3c, wedm/punching/laser) are the natural manufacturability constraints for any notch, bridge or hole; with 0.1 mm laminations the 1 mm floor binds. A narrow web also raises cut-edge loss share, which R3c already charges.
- Symmetric, mirrored features keep bidirectional operation; a bike motor motoring one way (regeneration in the same direction) could accept asymmetric tips, which give more ripple freedom. Inference only.

### Gaps
- No cited minimum slot/notch/bridge size for laser vs wire-EDM cut electrical steel was found.
- FE evaluation counts per study were not retrievable (full texts blocked).
