"""Two static hypotheses for transferring a local current expansion across paths."""

import numpy as np

from ..r22.model import STEP, require


def predict(m, tick, i, values=None):
    """Taylor expansion at the center, optionally with exact higher self terms.

    The extra energy for C and D is the map integral minus its local
    second-order Taylor polynomial. No approximation to the mixed part
    is changed. Neither hypothesis authorizes bridge use outside r22.
    """
    t = tick * STEP
    require(m.x[0] <= t <= m.x[-1] and i.shape == (4,) and np.all(i >= 0), "state")
    u, du = m.u(t), m.u(t, 1)
    d = i - u
    require(np.linalg.norm(d) < 24 and np.all(u[2:] > 0), "test range")
    H = m.H(t)
    p = m.p(t)
    psi = p + H @ d
    torque = m.w(t, 1) + m.p(t, 1) @ d + d @ m.H(t, 1) @ d / 2 - psi @ du
    w = m.w(t) + p @ d + d @ H @ d / 2
    if values is not None:
        a, b = np.asarray(values)
        z = d[2:]
        w += np.sum(a[:, 0, 0] - b[:, 0, 0] - b[:, 1, 0] * z - b[:, 2, 0] * z * z / 2)
        psi[2:] += a[:, 1, 0] - b[:, 1, 0] - b[:, 2, 0] * z
        H[2:, 2:] += np.diag(a[:, 2, 0] - b[:, 2, 0])
        torque += np.sum(
            a[:, 0, 1]
            - b[:, 0, 1]
            - b[:, 1, 1] * z
            - (b[:, 2, 1] + b[:, 3, 0] * du[2:]) * z * z / 2
        )
    return {"joule": w, "psi": psi, "h": H, "nm": torque}


def coefficients(tab, m, tick, i):
    u = m.u(tick * STEP)
    return np.array(
        [tab.coefficients(tick, x)[2:] for x in [i, np.r_[0.0, 0.0, u[2:]]]]
    )
