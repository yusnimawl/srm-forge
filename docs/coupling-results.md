# Coupled stroke check: results

Run 2026-12-14 on the LattePanda with `examples/coupling_check.py` (srmapp 0.22.0, srmcore 0.8.0, `screening`), own cache `cache-coupling`, `--workers 8`, one design at a time in a `systemd-run --user --scope` (MemoryHigh 20G, MemoryMax 24G, MemorySwapMax 4G). JSON: `docs/validation/coupling/coupling-<design>.json`.

Setups:
- a51649947f0f and d41eff3ddb1a: the check study 7843623a finalists (`bike_search export`, jacket setups; the check runs no heat model, so the cooling does not matter). Requirements of that study: 30 kW peak for 10 s, base 6630 r/min, top 19 890 r/min, 170 A device peak.
- 22cb25162f06: the 2026-12-08 ratio-15 winner (`runs/bike-full/setups/r15-jacket-winner.srm-setup.json`, matched to the design by geometry).

## Outcome: no coupled numbers

Every point reports "no stroke reaches the torque", at base speed (peak torque) and at top speed (peak power), for all three designs. The evaluation before it finds each design feasible.

| Design | Winding chosen by srmapp 0.22.0 | Current limit A | Evaluate s | Base point | Top point | Coupled solve s (base / top) |
|---|---|---|---|---|---|---|
| a51649947f0f | 101 turns, 2 paths, R 329.4 mΩ | 158.3 | 252 | no stroke | no stroke | 1.7 / 2.1 |
| d41eff3ddb1a | 111 turns, 2 paths, R 277.9 mΩ | 157.8 | 330 | no stroke | no stroke | 1.9 / 1.9 |
| 22cb25162f06 | 60 turns, 1 path, R 195.4 mΩ | 155.7 | 398 | no stroke | no stroke | 1.8 / 2.0 |

Run wall times: 261 s, 339 s and 409 s. Required, uncoupled and coupled torque, coupling change, passes, per-phase RMS currents and ripple are therefore not available.

Likely cause (not checked in code): the script asks the stroke for 1.12 x the required torque (builder's call B11) and takes 0.12 x required off afterwards. These designs are sized close to the requirement: their EM torque ratio at base speed was 1.108 (a51649947f0f) and 1.105 (d41eff3ddb1a) in the check study (srmapp 0.20.0), below 1.12, so no least-copper stroke reaches the asked torque. The winding the evaluation now chooses also differs from the stored ones (the winner had 46 turns and 118.7 A in its 2026-12-08 evaluation; 0.22.0 chooses 60 turns and 155.7 A).

Open for the magnetic design (Duet channel): ask the stroke for a torque the envelope reaches (for example the required torque plus the loss torque, or cap the ask at the envelope and report the shortfall), then rerun these three designs. Whether one pass is enough (all changes under 2 %) cannot be decided from this run.
