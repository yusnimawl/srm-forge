"""Replay the one-count trial using its original field cells and clocks."""

import os
from pathlib import Path
from unittest.mock import patch

from ..r48 import run as local
from ..r48.plan import digest, read, require
from ..r55.run import cached
from . import run as trial
from .edges import checked


def run(session):
    with (
        checked(),
        patch.object(trial.old, "cell", cached),
        patch.object(local, "cell", cached),
    ):
        trial.run(session)


if __name__ == "__main__":
    d = read(Path(os.environ["HOLD"]))["campaign57"]
    require(
        d["purpose"] == "recover-events"
        and d["through_pitch"] == 159
        and d["additional_s"] <= 1000
        and digest(trial.registration()) == digest(read(trial.HERE / "plan.json"))
        and trial.version("cvxopt") == trial.PLAN["cholesky"]["cvxopt"]
        and trial.old.provenance()["versions"] == trial.PLAN["versions"],
        "scope",
    )
    trial.guarded(f"replay-{len(d['receipts']):02}", d["additional_s"], run)
