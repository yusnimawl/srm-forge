# Rev B M03.1 · Drivetrain and screening evidence

**Owner accepted M02 at [f99b908](https://github.com/yusnimawl/srm-forge/pull/80) on 1 January 2027 as a conditional numerical result.**
M01 and M02 remain separate anchors. Physical qualification, hot boost, recovery, continuous operation and actual shifts remain open.
[Verified reference manifests](references.json) · [Study contract](duty.json) · [Source](../../../examples/m03_1/) · [Receipts](cost.csv)

## 1 · The same candidate ID contained different windings

[Fixed replay](identity.json) of December 8/6 case 22cb25162f06, 300 V, one path, copper. The final geometry and materials match.
The saved winner carries a 30 s legacy requirement. Keep that separate from the 10 s duty and the H-7.0 aluminium motor.
Values below are current-code electromagnetic envelope estimates from the three saved 20-turn maps. They exclude shaft debits.

| Source | Turns | Limit A | Hot Ω | 6,630 rpm kW | 19,890 rpm kW |
|---|---:|---:|---:|---:|---:|
| Search | 47 | 116.204 | 0.11987 | 33.007 | 37.915 |
| Rated | 46 | 118.731 | 0.11483 | 33.428 | 38.713 |
| Coupling setup | 60 | 155.720 | 0.19536 | 31.662 | 33.117 |

[Finalist import](https://github.com/yusnimawl/srm-forge/blob/62bbcfa/src/srmapp/bike_search.py#L304-L306) first drops fixed identity.
Rating reruns Auto. Export calls that same helper and writes 46 turns in geometry with no fixed winding.
The logs lack the intermediate ranking needed to separate final-stack map effects from thermal reselection.
Search used a 141.456 mm reference rescaled to 96.365 mm. Rating used the final length directly.

[Device peak change](https://github.com/yusnimawl/srm-forge/commit/805e001) widened the later map from 273.08 to 1,092.25 A at reference turns.
Both earlier limits reproduce 20 A/mm² and 5,461.61 A-turns. The later limit reproduces ripple clipping at 916/1,000 of 170 A.
[Coupling](https://github.com/yusnimawl/srm-forge/blob/bae1285/examples/coupling_check.py#L110-L130) followed Auto selection. It cannot explain a difference between these windings.
The original app versions are recorded. Exact launch binaries, historical polarity and full thermal rankings remain unverified.

## Replay boundary

The study wrapper preserves the resolved current separately from FixedWinding, rejects Auto and pins the original map.
Two unrestricted current-version scans stopped on system swap activity. Their outputs are excluded. No ranking, thermal or physical equivalence is claimed.
Use the checkout environment with BASE pointing to the service checkout and CPU affinity 8–15. Run from the isolated worktree.
Keep the local ledger and archives intact. Tests use published fixtures. New study commands require remaining authorization.

```bash
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 PYTHONPATH="$PWD:$PWD/src"
nice -n 12 taskset -c 8-15 python -m examples.m03_1.run identity 220
python -m pytest -q tests/app/test_m03_package.py
```
