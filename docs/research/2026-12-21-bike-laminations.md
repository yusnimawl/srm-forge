# Next bike experiment, 21 December 2026

**Test whether the inverter can produce the currents before optimizing more
shapes.** Compare the reference, Open slot and G1 · 04 under their own firing
angles at 355 V. Retain the [imposed-current results](../validation/shape-lab/summary.md)
for geometry comparisons. The experiment below is a proposal.

## What changes the decision

The 56-angle comparison gave G1 · 04 the highest saliency and the largest
ripple of the three. It saved about 19 W of estimated DC plus iron loss over
Open slot. All three extrapolate the iron loss fit. A change in the current
waveform or cut-edge assumptions could reverse that small loss advantage.

1. Freeze each 8/6 lamination, stack, 59 turns, two paths, fill and conductor
   area. Confirm the winding identity at export. Keep the 300 V December
   winding discrepancy separate. Use 10,342.8 and 15,912 r/min as reference points.
2. At each point tune turn-on, turn-off and current independently per design.
   Integrate phase voltage and resistance with coupled flux linkage. Check
   periodic convergence, device peak including ripple and winding RMS density.
   Keep the 170 A device limit and an explicit, configurable RMS screen.
3. Find the highest supported torque and the next failed request. Compare
   ripple and a consistent loss budget at the same delivered shaft output.
   Recheck the ranking at finer mesh and time steps separately. If a margin
   changes sign or a ranking reverses, resolve that uncertainty before selection.
4. Carry credible designs into a repeated-duty thermal calculation and a
   mechanical review. Report shaft power versus active mass and the limiting
   constraint. Follow the [order conditions](../HANDOFF.md#67-full-accuracy-finalists-and-the-supplier-order-gate).

[The in-wheel SRM study](https://doi.org/10.1109/TTE.2017.2766452) jointly
optimized geometry and switching angles and tested the resulting motor.
[Oak Ridge's framework](https://impact.ornl.gov/en/publications/a-framework-for-multiple-objective-co-optimization-of-switched-re/)
evaluates current profiles under voltage limits over the operating range.
These results support the method. Their performance figures do not transfer to this bike.

## Design for sheet manufacture

Optimize two planar patterns, one stator and one rotor. Repeat each around
the axis and through the stack. A pocket is a through-cut. Preserve load
paths to the hub, return paths in the yoke, the bore, the air gap, coil
clearance and tooth symmetry. Disallow floating islands and blind cavities.

- **Digital checks.** Require closed contours, one connected body per part,
  no crossings, minimum webs and coil fit. Re-import the DXF and compare the
  two iron areas and contours. Exclude the COILS reference layer from cutting.
- **Supplier checks.** Obtain minimum internal radius, slot and hole sizes,
  bridge limits, kerf compensation, burr and tolerance criteria for the actual
  grade, thickness and cutting process. Confirm insulation, stacking method
  and achievable compressed stack lengths. Use those values in the optimizer.
- **Assembly checks.** Re-evaluate with the actual stack and tolerances.
  Check centrifugal stress at fillets and windows, shaft fit, fatigue,
  bending speed, hot clearances, end windings and heat flow along the stack.
  Torque ripple alone cannot establish acoustic noise.

[Cutting trials](https://doi.org/10.1371/journal.pone.0288232) and
[measurements on stacked steel](https://doi.org/10.3390/en15217862) support
checking edge damage and process-dependent magnetic loss. A [multiphysics
SRM study](https://ieeexplore.ieee.org/abstract/document/9427101) includes
axial and radial paths in a transient thermal model.

## Audit of the 11 saved drawings

All 11 model hashes matched the [record](../validation/shape-lab/results.json).
Each DXF passed the existing flatness, topology and 1 mm web checks at 0.10 mm
sheet thickness. The web floor is a software screen. No supplier limits have
been confirmed. Open slot has no holes. G1 · 04 has eight stator and six rotor holes.

Ten imported iron models matched the saved contours exactly. G1 · 01 differed
slightly after CAD rounding. Its largest relative iron area difference was
0.00000542%. Wide rotor and Wide stator triggered the 10% area warning because
they remove 10.38% and 10.31% relative to their own plain outlines. Both
re-imported with the same iron areas as their saved shaped models.

## How to spend the next search budget

| Method | Use | Evidence to advance |
| --- | --- | --- |
| Latin hypercube sampling | Space-filling control with the same window choices and continuous bounds | Record valid designs, field solves, elapsed time and feasible tradeoffs. |
| NSGA-II | Keep as the first adaptive comparison for mixed geometry and holes | Use the same initial designs and evaluation budget as the control. One generation cannot establish an advantage. |
| Constrained Bayesian optimization | Try a surrogate for costly drive-aware evaluations if ordinary sampling stalls | Include proposal time. Compare against both baselines across several fixed seeds and repeat finalists with the original field solver. |
| 2D level-set optimization | Explore local material removal or addition on a promising section | Start with one symmetric sector. Enforce minimum widths in steel and void, convert to machinable contours, re-mesh and repeat all checks. |

Measure feasible Pareto hypervolume against fixed physical reference values,
using the same normalization and budget for every method. Count failed solves
and track the fraction that reaches both speeds. Preserve the lowest active
mass at each supported power. Keep the screening and verified sets separate.

[NEHVI](https://arxiv.org/abs/2105.08195) and its [log formulation](https://arxiv.org/abs/2310.20708)
motivate a trial under a small evaluation budget. [Published 8/6 rotor work](https://doi.org/10.1080/15325008.2017.1310769)
shows a level-set approach to torque ripple. Neither result establishes a
winner here. The [earlier optimizer study](srm-multi-objective-optimisation.md)
predates the owner's decision to reopen topology exploration.
