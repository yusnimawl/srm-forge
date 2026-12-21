# Bike stator and rotor search, 20 December 2026

**Keep the reference for mass, Open slot for smoothness and G1 · 04 for saliency.**
The 56-angle check puts Open slot 0.489 kg above the reference. It cuts
torque ripple by 7.34 percentage points and estimated DC plus iron loss by 88 W.
All three use the same imposed four-phase currents at 10,342.8 r/min.

## Finer comparison at 30.606 N·m mean electromagnetic torque

| Section | Stator / rotor Ø mm | Stack mm | Active kg | Ripple | Saliency at 80 A | DC + iron W | Loss per area kW/m² | Stress factor |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Reference | 179.73 / 92.93 | 78.13 | 9.041 | 43.9% | 2.421 | 2,885 | 65.4 | 5.39 |
| Open slot | 182 / 98 | 85.22 | 9.530 | 36.6% | 2.485 | 2,797 | 57.4 | 4.61 |
| G1 · 04 | 191.02 / 108.17 | 79.07 | 9.374 | 51.0% | 2.526 | 2,778 | 58.6 | 3.73 |

Open slot uses curved flanks without holes. G1 · 04 combines Wide rotor and
Open slot, with eight stator windows and six rotor windows. Its higher ratio
comes with **lower** aligned linkage, 0.118 versus 0.128 Wb·turn for the
reference. The ratio alone cannot predict useful torque or torque ripple.

## What the first generation found

Seven starting sections and four children solved. Two more proposals failed
the CAD radius tolerance. None beat 9.041 kg at equal mean torque. Wide stator
had the lowest predicted loss at 1,778 W and weighed 14.317 kg. Twin windows
weighed 8.36 kg before matching torque. It needed 11.43 kg after matching.

The [table](comparison.csv) lists all 11 at 24 angles and the three finer checks.
The [records](results.json) include dimensions, parents, survivors, input hashes,
field torque samples, regional estimates, stresses and matched points.
Section-level torque, linkage and loss use the original 78.131 mm stack.
The recorded source hashes match [the original draft](https://github.com/yusnimawl/srm-forge/tree/90eb4eda14fff34642e17e94d68bd5e96e0f9cb2).

## Search method

The [search](../../../examples/shape_lab/evolution.py) uses
[NSGA-II](https://doi.org/10.1109/4235.996017) with binary tournaments, blended
dimensions, random mutations and switches for pockets. It retains designs by
Pareto rank and crowding distance. A single generation tests this method.
It gives no evidence of convergence or superiority over random sampling.

- Vary outer diameters, pole arcs, curved flanks and window presence and radius.
  Keep 8/6 poles, a 0.4493 mm gap, pole symmetry, coil clearance and self-starting.
  This family allows holes in specific regions. Free material placement remains open.
- Minimize active mass, winding DC plus iron loss and ripple. Maximize the ratio
  of aligned to unaligned single-phase linkage at 80 A. Screen mechanical stress,
  RMS current density and device peak. The web table also separates iron and DC
  loss and includes heat per area, torque and stress on its broader front.
- Use continuous stack length for equal torque. Under imposed currents the 2D
  torque, linkage and iron watts scale with length. Recompute mass and resistance
  including fixed end turns. The seven lengths in the table use the same fields.
  The trial bounds are configurable sampling choices.

## What the numbers cover

The [alternating setup](../coupling/full-accuracy-2/seed3-33c2faff1cb9-s0-full.srm-setup.json)
uses 59 turns, two paths, aluminium 1350 and 10JNEX900. Interpolate the
[archived currents](base.json) periodically. Apply half the phase current
per path. At 50% fill, changing the slot changes conductor area.

- Ripple is peak-to-peak electromagnetic torque divided by its mean over one
  rotor pitch. The reference gives 30.635 N·m and 40.9% at 24 angles. The
  [archive](../coupling/polarity-iron-loss/summary.md) gives 30.641 N·m and 45.3%
  from 60 torque samples in stroke `886b4b9d03e13691`.
- Reference and Open slot retained 1,008 air-gap divisions at 56 angles.
  G1 · 04 went from 1,152 to 1,344, so its check also changes the mesh.
  The integrated electrical work per radian differs from average field torque
  by at most 0.20% in these three finer checks. Mesh convergence remains open.
- DC resistance assumes 120 °C. All designs extrapolate the iron loss fit
  above 1.3 T. Loss per area divides these two losses by the outer cylinder
  area. It omits heat paths, cooling, AC winding, stray and mechanical loss.
  Small predicted loss differences need confirmation.
- The 20 A/mm² RMS screen stays explicit. The largest imposed peak is 133.28 A.
  Each shape still needs its own 355 V drive solution, device check including
  switching ripple against 170 A, winding hot spot and duty cycle. The
  [cooling requirement](https://www.osti.gov/pages/servlets/purl/1880775#page=25)
  remains relevant even at low magnetic saturation.
- The [free-bore plane-stress check](../../../src/srmcore/solvers/elastic.py)
  uses centrifugal loading at 1.2 × 15,912 r/min. Divide the provisional
  552.9 MPa strength by peak von Mises stress and screen at 1.5. Check fillet
  resolution, fatigue, hot strength, side pull, gap closure and bearings separately.

## Decision before another search

Run each candidate with its own voltage-limited controls and refine mesh and
angle sampling independently. Keep the [order gate](../../HANDOFF.md#67-full-accuracy-finalists-and-the-supplier-order-gate).
Reference-machine gaps are 15% for aligned inductance and peak flux linkage and
19.2% for peak torque against a 10–15% target. Shaft output, heat and hardware
safety remain unverified. The polarity comparison and heat rating stay paused.

## Reproduce the screen

Use the [Linux environment](../../../README.md#development) with NGSolve and
web dependencies on an idle runner. Use a fresh output directory. These
commands perform the bounded field checks. The example writes a separate
report and leaves the live viewer unchanged.

```bash
source .venv/bin/activate
export TMPDIR="$PWD/runs/shape-repro/tmp"
export MPLCONFIGDIR="$TMPDIR/mpl" NUMBA_CACHE_DIR="$TMPDIR/numba"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
mkdir -p "$TMPDIR"
out="$PWD/runs/shape-repro/current.json"
python -m examples.shape_lab --output "$out" --solve --workers 5 --samples 24 --generations 1 --children 4 --seed 3
python -m examples.shape_lab.refine "$out" 6 10 --samples 56 --workers 4
```

Use `--diameter MIN_MM MAX_MM` to change the default 165–235 mm child range
and `--stacks` to change the 55–190 mm sweep. The reference keeps its original
point for comparison even when it falls outside custom search bounds.
Use `--extra` to add Latin hypercube samples. With no `--solve` or
`--generations` the first command builds outlines and DXFs only.

## Verification

Independent replay recovered all section models, parents and survivors.
All 11 layered DXFs re-imported within 0.000006% of the two iron areas.
The mechanical solver passed a rotating annulus check. The new solver
consumes a mesh and cannot affect magnetic maps. The digest includes it
and the magnetic engine revision stays at 1.

[CI passed on the original draft](https://github.com/yusnimawl/srm-forge/actions/runs/50653322518).
The 21 December repair replayed the same geometries and survivor list using
the saved screening results. The focused Python and API run passed 257 tests, with six
slow cases deselected. All 470 web tests passed with three workers. The build
passed with a large-chunk warning. See the [drawing audit](../../research/2026-12-21-bike-laminations.md).
