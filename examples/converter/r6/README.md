# Local matched-current test

Can coenergy from the fields on a common segment predict unseen intermediate
currents and angles? Restrict the patch to I1 + f (I2 − I1), f in [0, 1],
and ticks 35–36. Use quadratic angular interpolation of quintic Hermite
current jets. No excitation, extrapolation or global model claim.

Test f = ¼ and ¾ at ticks 35.25 and 35.75 respectively. Refine all mesh
lengths by 0.75 and double the moving-band divisions for the three I1
checks and the first new pair. Compare every point with the frozen gates.
Retain each valid result even on a model miss. A mesh shift that consumes
the available margin needs a discriminating test before acceptance.

Six serial reservations. r5 took 89 s. Allow 480 s including mesh construction
and failures for the costlier refined grid. Stop on invalid evidence or a guard.
No retry. Both current and angle derivatives have synthetic checks. Bound torque
and full tangent on the patch by the tensor Bernstein coefficients.
