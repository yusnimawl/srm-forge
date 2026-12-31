# What torque-profile optimization can do for the bike

**Keep a hard shaft-power test. Then optimize smoothness at equal output.**
[Lee, Seo and Kikuchi (2010)](https://doi.org/10.1007/s00158-010-0547-1)
smooth the torque remarkably in Fig. 8e. Table 2 also shows a 7.2% fall in mean
torque. That trade would hurt a bike already short of torque at base speed.

## What the authors actually tested

| Paper evidence | What it means here |
| --- | --- |
| §§2–4 and Table 1 use a three-phase 6/4 motor at 300 V and 1,000 r/min. | Sharing a bus voltage does not transfer the result to the four-phase 8/6 bike. |
| Table 2 changes stator and rotor arcs from 27° and 42° to 39° and 45°. The conduction command widens from 50° to 64.5°. | The geometry and switching change together. The study cannot assign the gain to either one alone. |
| At 48.1 A phase RMS, 138.5 N·m becomes 128.5 N·m. Fig. 8d shows a lower peak and a broader pulse. | A longer overlap may fill torque valleys. Compare winding loss as well as peak current. |
| §4.1 gives rotor material fractions of 71.3% and 46.4%. | That is 24.9 percentage points or about 35% relative reduction in this rotor metric. It is not a 35% lighter motor. |

## What to borrow from the solver

The paper gives each element a steel density, varies firing angles, and uses sequential linear
programming with bounded steps. It smooths inductance with a Fourier series and checks analytic
derivatives against finite differences in Fig. 6. Its weights change during optimization.
Compare candidates by their physical metrics, since a changing score cannot rank iterations reliably.

## What to keep in our solver

The paper assumes linear magnetics and drops winding resistance in its voltage integration.
Keep our nonlinear maps, phase coupling, hot resistance, device ripple allowance and bus checks.
Retune controls for each design at each speed. Higher aligned inductance alone can miss where
the torque is needed during commutation. The inverse-square speed scaling in §4 needs those assumptions.

## What we can measure now

[The drive audit](../../examples/drive_lab/gate_check.py) adapts the torque term of Eq. 26.
For uniformly spaced total electromagnetic torque samples, divide the sum by sample count.
The identity below separates the mean torque deficit from variation around that mean.
Use the same shaft target and each point's own mean iron loss and drag to set the EM target.

```text
target = (shaft watts + iron watts + drag watts) / angular speed
mean[(T / target − 1)²] = [(mean(T) − target)² + variance(T)] / target²
```

For example, a flat 8 N·m and a trace alternating between 8 and 12 N·m both score
0.04 against 10 N·m. Only the second delivers the mean. Report signed mean error,
RMS variation in N·m and [peak-to-peak ripple](../../src/srmapp/drive/ripple.py)
separately. A 52-position field trace can miss excursions between samples.

## What to test after the drive review

1. **Controls first.** Hold the iron and winding fixed. Use a bounded change to phase overlap at equal power. Locate torque valleys by rotor angle and check whether current or available bus voltage prevents filling them.
2. **One feature at a time.** Compare a smooth pole tip with a shallow radiused relief near the handover angle. Retune each with the same budget. Keep windows fixed to isolate the tip. Test rotor bridges separately.
3. **Only then consider free topology.** Vary material in one repeating sector. Check directional derivatives with central differences before scaling up. Remesh the binary contour and reject gains that disappear under a finer check.
4. **Select on feasible performance.** Show shaft output, losses, active kg and ripple side by side. Keep the non-dominated choices. No speed, thermal or supplier qualification follows from this exercise.

## Which code already helps

[Shape parameters](../../examples/shape_lab/geometry.py) include pole arcs, insets and windows.
[Field cut](../../examples/drive_lab/topology.py) removes material using a fixed-field proxy.
It cannot tell us how moving a pole face affects the torque trough under changed currents.
Use [the coupled drive](../../src/srmapp/drive/coupled.py) to check that interaction.

## What sheet metal requires

Keep the design two-dimensional with a constant extruded section. Protect the shaft, air gap,
winding window and load paths. Reject isolated islands, thin bridges, small holes and sharp
internal corners against supplier limits. Recheck [iron geometry](../../src/srmcore/topology/imported.py)
and the [DXF round trip](../../src/srmcore/topology/dxf_io.py) on the final cut contours.

Check nominal, eroded and dilated contours using actual cutting tolerances. This adapts
[Wang, Lazarov and Sigmund's robust projection idea](https://orbit.dtu.dk/en/publications/on-projection-methods-convergence-and-robust-formulations-in-topo/).
A valid DXF alone cannot establish safe web widths, edge quality or fatigue strength.
Keep tooling radii and tolerances open until the process is known.

## What the paper does not verify

The authors flag thin members in §4.1. Their §4.2 modal study concerns the bolted stator.
It cannot clear a perforated high-speed rotor. Recheck overspeed stress and displacement
on the real cut geometry using [the rotor mesh](../../examples/shape_lab/screen.py).
The steady thermal example omits iron loss and cannot rate our aluminium winding.

## Where a more advanced controller could help

[Moehle and Boyd (2016)](https://web.stanford.edu/~boyd/papers/sw_reluc_motor.html)
optimize current waveforms with saturation, coupling and electrical limits. After the drive
review, that could estimate what improved current control can recover before cutting new iron.
Replay any proposed waveform with realizable converter commands before crediting it.
