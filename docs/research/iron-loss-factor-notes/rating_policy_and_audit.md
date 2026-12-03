# Rating policy for an uncertain iron-loss model, and audit of the repo's iron factor

## Q1. Practice: nominal vs worst-case vs probabilistic rating; build factors; how a search should rank

### Takeaway
Industry practice is to calibrate a build/machine factor against measurement and carry only the residual as a margin; I found no source that stacks every uncertain input at its worst end at once. Web evidence here is thin (abstract-level), so the ranking-policy conclusions are inference.

### Cited Findings
- Simulation is matched to measurement with "loss correction", "machine" or "build" factors, which "can be as large as 2 or more"; calibrating takes modelling plus testing — [search summary over Warwick/Diva papers](https://wrap.warwick.ac.uk/id/eprint/192408/2/WRAP-Estimation-stator-iron-loss-build-factor-magnet-synchronous-machine-25.pdf)
- Stator iron-loss build factor (loss with stress and cut damage over undamaged) spans 5 % to 75 % increase; it is lower at higher torque because higher flux makes the material less affected — [Warwick WRAP](https://wrap.warwick.ac.uk/id/eprint/192408/2/WRAP-Estimation-stator-iron-loss-build-factor-magnet-synchronous-machine-25.pdf)
- Shrink fit can raise yoke iron loss about 30 %; manufacturing raised one motor's stator core loss 23 % at rated conditions; penalty larger at lower flux — [Warwick WRAP](https://wrap.warwick.ac.uk/id/eprint/192408/2/WRAP-Estimation-stator-iron-loss-build-factor-magnet-synchronous-machine-25.pdf), [Effects of Manufacturing Processes on Core Losses](https://www.researchgate.net/publication/341840384_Effects_of_Manufacturing_Processes_on_Core_Losses_of_Electrical_Machines)
- Thin steel (0.08 mm) measured about 53 % of the loss of 0.35 mm at the highest frequency tested — [AIP Advances 8, 047603](https://pubs.aip.org/aip/adv/article/8/4/047603/1032547/Magnetic-characterization-of-the-stator-core-of-a)
- Batch-to-batch material variation about 30 %; highest no-load iron loss 23 % above lowest in a repeatability study — [Warwick repeatability paper](https://wrap.warwick.ac.uk/id/eprint/175571/1/WRAP-repeatability-tests-validation-iron-loss-models-electrical-machines-2023.pdf)
- Iron loss fell up to 12 % when temperature rose 69 to 100 degC (the rated check uses no such relief) — [Diva measurement paper](https://www.diva-portal.org/smash/get/diva2:540069/FULLTEXT01.pdf)
- Monte Carlo on thermal networks is used as global sensitivity analysis; copper/slot conductivity and coolant inlet matter; MC copes with correlated parameters better than independent worst-case — [Global sensitivity, ALA SynRM thermal](https://www.researchgate.net/publication/384777979_Global_Sensitivity_and_Uncertainty_Analysis_for_Thermal_Design_of_Axially_Laminated_Synchronous_Reluctance_Machine), [Thermal design optimization via GSA](https://www.researchgate.net/publication/309776007_Thermal_design_optimization_of_electric_machines_using_a_global_sensitivity_analysis)
- Better loss/h calibration can reduce the safety margins applied for uncertainty (stated in a search summary of the Dias thesis) — [Coupled EM and thermal analysis](https://riut.utfpr.edu.br/jspui/bitstream/1/26214/1/coupledelectromagnetic.pdf)

### Inferences
- Typical published build factors (about 1.05 to 1.75 for stator iron, 2 as an upper "or more") are 2 to 6 times smaller than this repo's 3.3 to 13. The repo's factor is not a build factor: it is measured "iron and other" / model, so it absorbs stray load loss, AC copper, model coefficient error at high frequency (Kiyota 2014 Fig. 14 reports a correction of 4 at 1 kHz, 10 at 2.78 kHz for their own model).
- Using it as the iron loss in a worst-case row, stacked with 10 other worst-case rows, is far past a 95 % band; a rank-then-verify policy is the usual workable pattern (rank on nominal with a stated margin, verify the winner on a calibrated or conservative set, then calibrate on the first prototype). This is inference from practice, not a cited standard.

### Gaps
- No source found for a standard (IEC/IEEE) rule for thermal rating margins of machines with uncertain loss models, nor for worst-case-stacking vs Monte Carlo comparisons on motors. Targeted search ("tolerance stack-up thermal machine", "prediction interval winding temperature") not done.
- Search results were summaries; Warwick, Diva and Dias PDFs were not opened. Numbers above are as reported by the summaries: unverified against the full texts.

## Q2. Repo audit (read-only)

### Takeaway
The factor is applied to total (stator plus rotor) iron loss, twice per stroke (as heat and as shaft drag), with a continuous-conduction curve (10.9 to 13.0) that is held flat down to any frequency, from one machine, three points. It alone fails every winding, but in the diagnosis it fails mostly through the shaft-drag "no stroke" path, not the hot spot.

### Cited Findings (repo, file:line)
- Curves: `K_IRON_HI = ((1500, 3.3), (2780, 7.0))` at `src/srmapp/cooling.py:29`; `K_IRON_HI_CONTINUOUS = ((1740, 10.9), (2780, 13.0))` at `cooling.py:35`; `k_iron_hi` at `cooling.py:38-42`. `np.interp` holds the end values outside the points, so the single-pulse factor is 3.3 at every frequency below 1500 Hz and 7.0 above 2780 Hz.
- Continuous factor is `max(single, continuous)` (`cooling.py:42`), so a continuous-conduction stroke at any frequency below 1740 Hz gets 10.9 (a held value with no measurement; the note at `cooling.py:225-226` and `docs/r3-loss-results.md` line 383 admit it). Chosen per stroke by `psi_on > 0` (`src/srmapp/thermal.py:221-223`).
- Derivation (`docs/r3-loss-results.md` lines 220-262, 340-390): ratio = measured Kiyota "iron and other losses" (input - output - copper - mechanical) over the model's nominal iron loss on ONE machine, the Kiyota 18/12, with 10JNEX900. Rule R: largest ratio over both stator yokes (16.3 and 15.5 mm) and both current variants (current-matched and torque-matched strokes), rounded up to 0.1.
  - Single pulse: 3.3 from point (a) 2768 rpm / 554 Hz ratio 3.204 (not at 1.5 kHz; (c) at 1.5 kHz is 2.909); 7.0 from f5 (30 kW, 13 900 rpm, 2.78 kHz) 6.961.
  - Continuous: 10.9 from (b) 8700 rpm 1740 Hz 10.884; 13.0 from f7 (99 kW) 2.78 kHz 12.953. Only three continuous points: (b), f6 (9.98), f7. Yoke 15.5 mm values are lower (10.32, 9.89, 12.34).
  - Measured figure also holds stray load and AC copper loss, which the data do not separate (`r3-loss-results.md` finding 1: "over-states the iron error; pessimistic side"). The rated set also adds AC copper separately (`thermal_load.point_heat`, `ac_parts`, `thermal_load.py:53-54`) and mechanical loss separately (finding 5 says the measurement excludes mechanical, so not double counted there). AC copper and stray are therefore plausibly counted twice (unverified: depends on how the model's skin/proximity compares at Kiyota's points; not checked).
- Applied to total iron loss including rotor: yes. `point_heat` (`thermal_load.py:47-55`) builds stator and rotor element losses, then `iron = domain.from_em(*em) / volume * iron_factor` multiplies both. The Kiyota ratio is measured/total model (stator + rotor) per the table caption; I did not check the check script to confirm the model figure is stator+rotor (unverified). Fig. 14-style measured data cannot separate rotor from stator, so the rotor share carries the same multiplier by assumption.
- Same at all frequencies? No: piecewise linear in stator electrical frequency, f = rpm/60 x N_r (`cooling.py:221`), flat outside the points. Rotor elements see a lower frequency (rotor pole-pass frequency differs) but get the stator-frequency factor.
- Factor enters twice per stroke: as heat (`thermal_load.py:55`) and as shaft drag torque (`thermal.py:353, 373, 405`: loss torque = (iron_w x factor + mech)/omega added to the required torque, then multiplied by `torque_factor`). `docs/r5-thermal-results.md` line 493 says all iron loss counts as drag (safe side). At 6630 rpm with factor 10.9 the loss torque can exceed what the EM envelope has left, giving "no stroke".
- Other rows are small: with the iron row off, every other row passes alone on every winding, `runs/rated-row-diagnosis/summary.md`. Headroom (K) for 30x1@136.1A, design 1: nominal 46.0; cross_wire 44.7; cooling_h 45.9; lamination_k 44.1; contact 36.5; liner 34.7 (largest single non-iron cost, about 11 K); iron -3.4; all -17.7 (`checks.jsonl`). The `em_torque` row (torque factor 1.10) fails alone on 33x1 and 66x1 and on 46x1/92x1 (em_ratio 1.106 to 1.108, below 1.10 x margin).
- Diagnosis detail (`checks.jsonl`): iron row fails 12/12 windings on design 1 and 12/12 on design 2, but the reason differs: 30x1 fails "hot spot above the limit" at peak 19 890 rpm by only 3.4 K; 46x1 fails "no stroke reaches the required torque" at 6630 rpm (a low speed, f = 442 Hz on 6/4 where a held 10.9 may apply) with headroom +65.7 K; 45x1 "no stroke" at 13 260 rpm with +4.1 K. So many iron-row failures are electromagnetic torque-shortfall from drag, not thermal.
- 'all' set mostly fails at 6630 rpm (first rated speed) with "no stroke" or hot spot -17.7 K (30x1); the checker stops at first failing speed.
- Document state: `docs/bike-v1-gates-results.md` ~line 299: rated peak is 0.26 to 0.47 of EM peak; cause "not yet separated" between iron factor, shaft-torque loss and heat limit. The diagnosis in `runs/rated-row-diagnosis` is that separation: iron row.
- Nominal rows set iron_factor 1.0, i.e. the nominal check uses the model's own iron loss, which is 3 to 13 times below the measured "iron and other" on Kiyota. The nominal set is therefore optimistic by construction; the rated set is pessimistic by the same ratio with its pessimism concentrated in one row.

### Inferences (suspected double counting / over-conservatism)
1. Factor applied to loss that is partly AC copper and stray (measured "iron and other"), while AC copper is added separately (`thermal_load.py`) — double count; size unknown.
2. Factor also scales drag torque (`thermal.py:353/373`), then `torque_factor` (1.10) multiplies the sum, then em_torque row and mechanical_loss unfavourable row: loss torque is inflated by 1.10 x 3.3-13 x (1 + mech high). Failures at 6630 rpm come from this stacking, not a heat limit.
3. `K_IRON_HI_CONTINUOUS` held at 10.9 below 1740 Hz (`cooling.py:35`, `thermal.py:223`): at the rated base speed of a bike motor, a continuous-conduction stroke (likely at high current/low speed) gets a factor three times the single-pulse one with no measurement at that frequency. Strong candidate for over-conservatism; and the ratio growth with frequency (3.3 at 0.55 kHz to 13 at 2.78 kHz) suggests the relevant error source (high-frequency/skin/stray) is much smaller at low frequency.
4. The continuous ratio grows with load (higher current ⇒ more AC copper and stray, which is not iron). Tying "continuous" to iron loss frequency via `psi_on` mixes a current effect into an iron factor.
5. Rule R takes the max over 2 yokes x 2 variants then rounds up, then stacks it with ten other rows: this is a worst-case for 1 machine, 3 points; no confidence level is stated.
6. The 8/6 screening case in `bike-v1-gates-results.md` line 31 already shows the factor 3.2 costs 10 to 12 % of rated torque on a small machine: material even before the continuous curve.

### Gaps
- Not verified: whether Kiyota ratio uses stator+rotor model total; how much of the measured "iron and other" is AC copper in the model; the speed/frequency/stroke type at which each diagnosis winding actually failed (only first failing speed is logged).
- The Kiyota 2012/2014 papers were not re-read here.

## Q3. Options for the code

### Takeaway
Best honest, low-effort path: rank on nominal plus a stated hot-spot margin; run the rated check with a calibrated-band iron factor (not the held 10.9) at the required speeds; make the factor an owner-calibratable input; state accuracy as a band.

### Cited Findings
(Repo facts as above; no external source beyond Q1.)

### Inferences (each with honesty / effort, owner target 10 to 15 %)
A. Keep as is. Honest on safety, but designs fail even on rated-row-by-row nominal-pass; the search returns no rated winner; accuracy statement is "rated is far below nominal", no band. Effort 0. Not recommended.
B. Rated set = nominal iron factor 1 plus a confidence band on iron (e.g. 1 to measured-fit upper); rated kW/kg reported as a band between nominal and rated. Matches `PEAK_BAND_NOTE`. Honest if the band is stated. Effort small (reporting).
C. Split the factor: (i) a pure iron part (literature build factor about 1.2 to 2, cited above) in the heat and drag; (ii) a separate "stray/extra loss" term not scaled by the model's iron loss and not counted again with AC copper. Needs a Kiyota re-fit; honest because the iron and "other" parts are separated; medium effort; the data may not separate them (open).
D. Cap the continuous curve to the frequency range measured: below 1740 Hz interpolate down to the single-pulse value (or to 1.0 at 0) instead of holding 10.9. Over-conservatism removed only where unmeasured; must be flagged as extrapolation. Small effort (one function, `cooling.py:38`), test update.
E. Rank on nominal plus a stated margin on hot-spot headroom (e.g. require nominal headroom at least X K, X from the rated rows excluding iron, here about 11 K from the liner), then verify only the shortlist on the rated set. Cheap, honest if the margin is stated as the non-iron rows' spread plus an iron allowance. Medium-small effort.
F. Run the rated check at the actually required speeds only (the check already does this; the rated rating loops speeds from base). Verify whether the base-speed stroke needs drag at all: no extra effort beyond reading. Small gain.
G. Prototype calibration input: owner supplies a measured iron-and-other loss at a speed/torque; factor becomes (measured/model) with a measured uncertainty. Most honest; effort medium (field in `Requirements`/`CoolingSetup`, setup file, web form); needs a first prototype.
H. Probabilistic band (Monte Carlo on the thermal network with distributions per row): the thermal network solve is cheap per point but strokes are costly; rows are bounded intervals, not distributions, so MC would need invented distributions. Not recommended now.
Recommended combination: D plus E now (cut the unmeasured extrapolation; rank on nominal with a stated margin; verify on rated), B in the report, G as the owner's later calibration; C only if a source splits stray loss.
Accuracy statement: the iron-driven thermal limit on the bike would be reported as a band (nominal to rated), not a point within 10 to 15 %; the Kiyota gap (3 to 13x) is far outside the owner target until calibrated on a prototype. Say so plainly.

### Gaps
- No published standard to anchor a "stated margin" value; E's X is a design choice.
- Effort figures are estimates, not measured.
