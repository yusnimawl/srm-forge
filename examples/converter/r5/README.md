# Matched-current registration

Does the neighboring fit preserve coenergy change and positive incremental
inductance at fixed current? Use the [frozen states](plan.json) in order.
Keep the r4 geometry, winding, NGSolve and mesh. No substitution or retry.
The r4 timing suggests about 90 s including startup. Limit the entire serial
worker to 300 s and six reservations, including controls and interruptions.

The first field in each group repeats an archived endpoint. Absolute repeat
limits are 10 nWb·turn, 10 µN·m and 1 nH, well above roundoff and the relative
Newton tolerance of 1e-8 at these scales, yet far below the magnetic gates.
Allow 1 µJ for the energy identity at each scale, roughly ten times the solver
tolerance times 10 J. These are consistency checks only.

Use exact mechanical ticks. Require the original mesh size, positive band
areas, the 5° minimum and identical preflight and solve mesh hashes. All
three positions passed geometry preflight. Keep model discrepancies and
continue after valid fields. Stop on a failed control, invalid field or guard.
The archived stroke records lack paired energies, so both controls are needed.

The support metric projects onto the two local calibration endpoints at each
angle and separately measures Euclidean distance to the closed segment.
Outside that segment, even projected interpolation uses transverse extrapolation.
The wider knot range includes zero and any loaded anchor. Keep differences in
energy bias diagnostic until field and moving-band uncertainty are bounded.
