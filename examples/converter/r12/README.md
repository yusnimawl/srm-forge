# Zero-state startup calibration

Eleven full-mesh zero states on ticks 20 to 54. The nominal carrier offsets
first sample at 0, 12.5, 25 or 37.5 µs. The archived 50 µs latency and
0.6 µs turn-on delay put first actuation near ticks 20–35. This is a
calibration bracket, with no switching or applied voltage.

Recover H and its angular derivative from nodal sensitivities and the
virtual-work band derivative. Check the exact off state and four-phase
matrix at each tick. Interpolate H by angular Hermite polynomials and test
the quadratic potential against the three known tick-42 turn-on samples.
Keep existing gates. Open phases retain induced linkage.

One worker, 11 reservations and 240 s maximum including startup. The r9
controls took 89 s for six nonlinear solves. Here the solution is zero
and only sensitivity factorization remains. Stop on first invalid field,
identity or resource interruption. No retries. Fresh tests require a
separately frozen prediction. No independent or switched claim here.
