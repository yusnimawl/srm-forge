"""Static Hermite interpolation between two independent nonlinear current paths."""

import numpy as np

from ..r35.local import build
from ..r37.plan import require
from ..r39.model import chart


def models():
    # The interpolation coordinates need continuous angular derivatives.
    return build()[0], chart(False)


def endpoint(m, t, eps=0):
    def jet(poly):
        return poly(t) + 1j * eps * poly(t, 1) if eps else poly(t)

    return tuple(jet(f) for f in [m.u, m.w, m.p, m.H])


def inner(a, b):
    return (a * b).sum(axis=-1)


def mv(A, b):
    return (A @ b[..., None])[..., 0]


def terms(a, b, i):
    u, w, p, H = a
    v, g, q, G = b
    D = v - u
    n = D / inner(D, D)[..., None]
    s = inner(i - u, n)
    z = i - u - s[..., None] * D
    f1 = inner(D, p)
    f2 = inner(D, mv(H, D)) / 2
    c = g - w - f1 - f2
    d = inner(D, q) - f1 - 2 * f2
    e = inner(D, mv(G, D)) / 2 - f2
    scalar = [w, f1, f2, 10 * c - 4 * d + e, -15 * c + 7 * d - 2 * e, 6 * c - 3 * d + e]
    r = mv(H, D)
    t = mv(G, D)
    gradient = [p, r, 3 * (q - p) - 2 * r - t, 2 * (p - q) + r + t]
    return n, s, z, scalar, gradient, H, G - H


def horner(c, s):
    a = b = d = 0
    for x in reversed(c):
        d, b, a = d * s + 2 * b, b * s + a, a * s + x
    return a, b, d


def evaluate(a, b, i):
    n, s, z, c, g, H, dH = terms(a, b, i)
    w, dw, d2w = horner(c, s)
    p, dp, d2p = horner(g, s[..., None])
    M = H + s[..., None, None] * dH
    h = mv(M, z)
    value = w + inner(z, p + h / 2)
    if np.iscomplexobj(value):
        return value
    D = b[0] - a[0]
    P = np.eye(4) - D[..., None] * n[..., None, :]
    PT = P.swapaxes(-1, -2)
    first = dw + inner(z, dp + mv(dH, z) / 2)
    flux = first[..., None] * n + mv(PT, p + h)
    mixed = mv(PT, dp + mv(dH, z))
    hess = (
        PT @ M @ P
        + mixed[..., None] * n[..., None, :]
        + n[..., None] * mixed[..., None, :]
        + (d2w + inner(z, d2p))[..., None, None] * n[..., None] * n[..., None, :]
    )
    return value, flux, hess, s


def state(pair, t, i):
    m, n = pair

    def ends(e):
        return endpoint(m, t - np.pi / 3, e), endpoint(n, t, e)

    w, p, h, s = evaluate(*ends(0), i)
    require(
        -1e-10 <= s <= 1 + 1e-10
        and w >= 0
        and i @ p >= w
        and np.linalg.eigvalsh(h).min() > 1e-6
        and abs(h - h.T).max() <= 1e-11,
        "surface",
    )
    eps = 1e-20
    torque = evaluate(*ends(eps), i).imag / eps
    return {"joule": w, "psi": p, "h": h, "nm": torque}


def screen(pair):
    m, n = pair
    ts = np.linspace(n.x[0], m.x[-1] + np.pi / 3, 1057)
    a = endpoint(m, ts - np.pi / 3)
    b = endpoint(n, ts)
    for s in np.linspace(0.0, 1.0, 41):
        i = a[0] + s * (b[0] - a[0])
        w, p, H, _ = evaluate(a, b, i)
        eig = np.linalg.eigvalsh(H)[:, 0]
        require(np.isfinite(eig).all(), "domain")
        yield s, eig.min() * 1e6, np.sum(eig <= 1e-6), min(w), min(inner(i, p) - w)


def dual(end):
    i, w, p, h = end
    return p, inner(i, p) - w, i, np.linalg.inv(h)


def inverse(pair, t, i):
    """Interpolate stored energy in flux, then impose the same test currents."""
    m, n = pair

    def ends(e):
        return dual(endpoint(m, t - np.pi / 3, e)), dual(endpoint(n, t, e))

    a, b = ends(0)
    diff = b[2] - a[2]
    fraction = (i - a[2]) @ diff / (diff @ diff)
    x = a[0] + fraction * (b[0] - a[0])
    for _ in range(12):
        energy, y, M, s = evaluate(a, b, x)
        require(
            0 <= s <= 1 and np.linalg.eigvalsh(M).min() > 0 and energy > 0,
            "dual iterate",
        )
        if np.max(abs(i - y)) < 1e-10:
            eps = 1e-20
            torque = -evaluate(*ends(eps), x).imag / eps
            H = np.linalg.inv(M)
            require(
                np.linalg.eigvalsh(H).min() > 1e-6
                and abs(H - H.T).max() <= 1e-11
                and x @ i >= energy,
                "response",
            )
            return {"joule": i @ x - energy, "psi": x, "h": H, "nm": torque}
        x = x + np.linalg.solve(M, i - y)
    raise ValueError("dual iteration cap")
