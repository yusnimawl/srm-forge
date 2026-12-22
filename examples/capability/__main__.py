"""Local entry point. FE is explicit and never starts from a report command."""

import argparse
import os
import subprocess
import sys
from pathlib import Path


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--base", type=Path, required=True, help="read-only source checkout with map caches and web queue"
    )
    p.add_argument("--out", type=Path, required=True, help="private study directory")
    p.add_argument("action", choices=["screen", "compare", "refine", "coupled", "report", "test"])
    p.add_argument("cases", nargs="*", help="id:bus:rpm[:rank[:fraction[:samples]]]")
    a = p.parse_args()
    base = a.base.resolve()
    out = a.out.resolve()
    root = Path(__file__).resolve().parents[2]
    if not (base / "srmweb.db").is_file() or out == base or out == root:
        p.error("check roots")
    if a.action == "coupled" and not a.cases:
        p.error("name at least one field case")
    if a.action != "coupled" and a.cases:
        p.error("only coupled accepts cases")
    temp = out / "tmp"
    temp.mkdir(exist_ok=True, parents=True)
    env = dict(
        os.environ,
        BASE=str(base),
        OUT=str(out),
        TMPDIR=str(temp),
        MPLCONFIGDIR=str(out / "mpl"),
        PYTHONPATH=str(root) + os.pathsep + str(root / "src"),
        OPENBLAS_NUM_THREADS="1",
        MKL_NUM_THREADS="1",
        OMP_NUM_THREADS="1",
        PYTHONDONTWRITEBYTECODE="1",
    )

    def run(*cmd):
        subprocess.run([sys.executable, "-u", "-m", *cmd], env=env, cwd=root, check=True)

    if a.action == "test":
        run("pytest", "-q", "tests/app/test_motor_capability.py", "tests/app/test_block_a.py")
        return
    actions = {
        "screen": ["models", "screen", "gears"],
        "compare": ["gears"],
        "refine": ["refine", "handover"],
        "coupled": ["coupled"],
        "report": ["analysis", "plots"],
    }
    for mod in actions[a.action]:
        run("examples.capability." + mod, *a.cases)


if __name__ == "__main__":
    main()
