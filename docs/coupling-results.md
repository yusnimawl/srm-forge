# Coupled stroke check: results

Run 2026-12-14 (rerun at 22:14 WIB after PR #67, merge 9580863) on the LattePanda with `examples/coupling_check.py` (srmapp 0.22.0, srmcore 0.8.0, `screening`), own cache `cache-coupling`, `--workers 8`, one design at a time in a `systemd-run --user --scope` (MemoryHigh 20G, MemoryMax 24G, MemorySwapMax 4G). JSON: `docs/validation/coupling/coupling-<design>.json`.

Setups:
- a51649947f0f and d41eff3ddb1a: the check study 7843623a finalists (`bike_search export`, jacket setups; the check runs no heat model, so the cooling does not matter). Requirements of that study: 30 kW peak for 10 s, base 6630 r/min, top 19 890 r/min, 170 A device peak.
- 22cb25162f06: the 2026-12-08 ratio-15 winner (`runs/bike-full/setups/r15-jacket-winner.srm-setup.json`, matched to the design by geometry).

## Results (rerun after PR #67)

The script now lowers the asked torque in 1 % steps, down to 70 % of the required torque, until a stroke exists; "ask %" is the share it reached. Required (need) is the required shaft torque at that point: 43.21 N·m at base speed (30 kW at 6630 r/min) and 14.40 N·m at top speed (30 kW at 19 890 r/min). Torques in N·m: asked = need x ask %; uncoupled = the map's torque at the stroke angles, phases summed; coupled = with every phase excited at once. Ripple is peak-to-peak over mean, uncoupled / coupled. Irms is the phase RMS current, uncoupled / coupled.

| Design (winding) | Point | r/min | Need | Ask % | Asked | Uncoupled | Coupled | Change % | Passes | Settled | Ripple u / c | Irms u / c A | Per-phase Irms A | Asym % |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| a51649947f0f (101 turns, 2 paths, 158.3 A) | base | 6630 | 43.21 | 94 | 40.62 | 40.64 | 45.28 | +11.44 | 1 | no | 0.259 / 0.496 | 88.2 / 88.2 | A-D 88.21 each | 43.23 |
| | top | 19 890 | 14.40 | 98 | 14.14 | 14.15 | 18.15 | +28.30 | 1 | no | 0.864 / 0.748 | 78.0 / 78.0 | A-D 77.95 each | 36.05 |
| d41eff3ddb1a (111 turns, 2 paths, 157.8 A) | base | 6630 | 43.21 | 94 | 40.65 | 40.66 | 45.53 | +11.97 | 1 | no | 0.788 / 1.280 | 98.8 / 98.8 | A 98.77, B 98.80, C 98.80 | 49.16 |
| | top | 19 890 | 14.40 | 99 | 14.27 | 14.28 | 19.56 | +36.95 | 1 | no | 2.276 / 2.089 | 105.5 / 105.5 | A 105.48, B 105.48, C 105.51 | 46.13 |
| 22cb25162f06 (60 turns, 1 path, 155.7 A) | base | 6630 | 43.21 | 94 | 40.67 | 40.69 | 42.14 | +3.57 | 1 | no | 0.321 / 1.111 | 90.2 / 90.2 | A-D 90.25 each | 66.75 |
| | top | 19 890 | 14.40 | 98 | 14.12 | 14.12 | 22.89 | +62.14 | 1 | no | 0.983 / 1.309 | 88.5 / 88.5 | A-D 88.51 each | 68.12 |

Times (s): a51649947f0f evaluate 53, total 181; d41eff3ddb1a evaluate 104, total 241; 22cb25162f06 evaluate 146, total 292 (the maps were in the cache from the first run). Each coupled solve took about 2 s.

**No change is under 2 %**: the coupled torque is 3.6 % to 62 % above the uncoupled torque, larger at top speed (28 to 62 %) than at base speed (3.6 to 12 %). Every point printed one pass with a change of 0.00 % and the flag UNSETTLED, and the coupled phase RMS currents equal the uncoupled ones; how the script reaches that flag after one pass was not checked here. The mutual-flux asymmetry is 36 to 68 % of phase A's peak flux. No stroke exists at 100 % of the required torque for any design at either point (ask 94 % at base speed, 98 to 99 % at top speed).

### Diagnostic: uncoupled FE (22cb25162f06, 2026-12-14)

Rerun of the winner with `--uncoupled-fe` (same setup, `cache-coupling`, `--workers 8`, same scope limits; 263 s, evaluate 143 s): phase A is solved alone in FE at the stroke currents and summed over the phases, so map minus uncoupled FE is the map's interpolation error and coupled minus uncoupled FE is what the all-phase solve adds. JSON: `docs/validation/coupling/coupling-22cb25162f06-ufe.json`.

| Point | Drive | Uncoupled (map) | Uncoupled FE | First pass | Coupled | Map vs FE % | Coupled vs uncoupled FE % | Asym % |
|---|---|---|---|---|---|---|---|---|
| base 6630 r/min | 40.67 | 40.69 | 40.41 | 42.14 | 42.14 | +0.7 | +4.3 | 66.75 |
| top 19 890 r/min | 14.12 | 14.12 | 13.29 | 22.89 | 22.89 | +6.2 | +72.2 | 68.12 |

Torques in N·m. The map reads 0.7 % (base) and 6.2 % (top) above phase A alone in FE, so interpolation explains little of the gap; the all-phase FE solve at the same currents gives 4.3 % (base) and 72 % (top) more than phase A alone summed. First pass equals coupled (one pass, unsettled: the re-run of phase A's voltage equation with the mutual flux found no stroke), so the coupled column is the all-phase FE torque at the drive model's own currents. The 8/6 test motor gave 1.3 to 2.8 % and 5.7 to 7.5 % asymmetry; these 4 to 72 % and 67 to 68 % are far outside that and are not checked further here.

The first run (before PR #67, every point "no stroke reaches the torque") is kept in `runs/coupling/first-run/` on the LattePanda.
