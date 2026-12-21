# srm-forge

Design and compare radial switched reluctance motors. The Python engine builds
flux-linkage and torque maps. The search evaluates windings, drive performance,
losses and thermal limits. The local web app manages cases and studies.

## Start here

- **Develop with ChatGPT or Codex** — read [AGENTS.md](AGENTS.md).
  [CLAUDE.md](CLAUDE.md) points to the same instructions.
- **Continue the bike project** — start with the [bike roadmap](docs/ROADMAP.md)
  and the [polarity experiment](docs/validation/coupling/polarity-iron-loss/summary.md).
  Check [progress and the Tracker](https://app.notion.com/p/41c7b4b6b24e81f290a8e0e6fcc982cd)
  and the [review of the recovery proposal](docs/reviews/2026-12-20-recovery-review.md).
- **Compare stator and rotor shapes** — open Shapes in SRM Web. See the
  [equal torque comparison](docs/validation/shape-lab/summary.md) for the
  evolutionary search, the finer checks and the limits of this screen.
- **Find evidence** — see the [reports](docs/reports/README.md),
  [engine validation](docs/validation-report.md), [bike results](docs/bike-v1-gates-results.md)
  and [coupling results](docs/coupling-results.md).
- **Run a study** — follow the [bike search guide](docs/bike-search.md).
  For hardware, use the [HIL guide](hil/README.md).

## Development

Use Linux with Python 3.12 or newer. [Fast CI](.github/workflows/ci.yml)
tests Python 3.12 and 3.14. Windows is untested. On Ubuntu install
`libglu1-mesa libxcursor1 libxft2 libxinerama1` for Gmsh.
Run these commands from the repository root.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev,ngsolve,web]"
python -m pytest -q tests/test_import_rules.py tests/app/test_app_layering.py tests/maps/test_engine_revision.py
python -m pytest -m "not slow"
```

Add the `hil` extra for the hardware rig. See [machine setup](docs/remote-setup.md)
before running slow tests or working on the shared runner.

## Web app

Use Node.js 26 or newer. With the virtual environment active, run

```bash
npm --prefix web ci
npm --prefix web run build
srmweb
```

Open <http://127.0.0.1:8000>. A non-loopback host requires `SRMWEB_TOKEN`.
Hardware and custom controllers require loopback. See [frontend development](web/README.md).

## Versions and licence

Read the package versions from [srmcore](src/srmcore/__init__.py),
[srmapp](src/srmapp/__init__.py), [srmweb](src/srmweb/__init__.py),
[srmsil](src/srmsil/__init__.py) and [web](web/package.json).
The [project metadata](pyproject.toml) tracks srmcore. Licensed under
[GPL-3.0-or-later](LICENSE).
