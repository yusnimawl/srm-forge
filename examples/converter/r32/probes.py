"""Prepare independent current and angle checks between direct placement samples."""

import numpy as np

from ..r29.model import Extension, build
from ..r31.plan import PREVIOUS, STEP, read, require
from ..r31.rebuild import rows


def chart():
    fields = [
        {**r["physical"], "amps": r["amps"], "theta": r["theta"], "mixed": r["mixed"]}
        for r, _ in rows()
    ]
    start = read(PREVIOUS)["snapshots"][-1]
    return Extension(build(), np.array(start["amps"]), fields)


def vectors(m):
    """Chord midpoints with a perturbation on the largest current."""
    samples = [read(PREVIOUS)["snapshots"][-1]["amps"], *[r["amps"] for r, _ in rows()]]
    for j, (a, b) in enumerate(zip(m.x[:-1], m.x[1:], strict=True)):
        t = (a + b) / 2
        i = (np.array(samples[j]) + samples[j + 1]) / 2
        amp = np.argmax(i)
        short = (b - a) < 0.003
        i[amp] += (-1) ** j * (0.02 if short else 0.45)
        require(i.min() >= 0, "control")
        yield f"p{j:02}", t / STEP, i
