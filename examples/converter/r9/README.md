# Nonlinear field reduction pilot

Repeat the six r5 fields to recover missing nodal A and its four current
sensitivities. Require original mesh, controls and coenergy within 1 µJ.
Time estimate 90 s based on r5. Cap 360 s, six reservations, no retries.
Keep nodal data private. Preserve every earlier control as regression evidence.

Test ten modes from the two midpoint fields against thirty from the six fields.
Keep the nonlinear material laws, all integration points and the moving band.
Use a separate saved-snapshot calculation capped at 180 s, with no new fields.
Test the two r6 points, critical, overlap and frozen_neighbor, plus zero and
anchor checks. Apply existing magnetic limits and report warm update cost.

The reduced potential is stationary coil work less stored field energy.
Differentiate with respect to each of four currents and compute torque by a
virtual band rotation at fixed coordinates. No experimental switched run.
The pilot tests a method. Independent fields must follow any candidate freeze.
