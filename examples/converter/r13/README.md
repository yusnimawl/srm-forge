# Test low-current reach at new angles

Freeze twelve predictions from r12. Use the center sample and archived encoder,
50 µs control delay and 0.6 µs turn-on delay to locate four starting angles.
Solve H_active i = 293 V × elapsed time at 5, 24 and 45 µs as a static
sampling rule only. The open currents are zero. This is neither an imposed
waveform nor a simulation. The bridge remains gated.

One serial worker, 12 reservations, 360 s maximum including setup. Estimate
about 165 s from r10. Require r4 limits at each point. Retain all valid
comparisons even after a model miss. Stop on guard or invalid reference.
No retries. Do not use a failed region for replay.
