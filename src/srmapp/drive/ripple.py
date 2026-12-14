"""Torque ripple of a stroke: peak to peak over the mean, from a torque trace over one rotor pole pitch."""
import numpy as np

from .envelope import line_current


def ripple(torque: np.ndarray) -> float:
    """(max - min) / mean of a torque trace; NaN when the mean is not positive."""
    torque = np.asarray(torque, dtype=float)
    mean = float(torque.mean())
    return float((torque.max() - torque.min()) / mean) if mean > 0 else float("nan")


def torque_ripple(torque: np.ndarray, n_phases: int) -> float | None:
    """(max - min) / mean of the sum of the phase torques; `torque` is phase A over one rotor pole pitch, and the
    phases are phase A shifted by one stroke angle each (`envelope.line_current`). None when the sum is not finite
    or its mean is not positive."""
    total = line_current(np.asarray(torque, dtype=float), n_phases)
    if not np.all(np.isfinite(total)) or not total.mean() > 0:
        return None
    return float((total.max() - total.min()) / total.mean())
