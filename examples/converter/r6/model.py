"""Local energy surface on just one common current segment and mechanical tick."""

import numpy as np

from ..r3.model import Slice
from ..r5.plan import BASE, STEP, read, require

DATA = BASE / "m01-r5"


class Patch:
    def __init__(self):
        self.ends = np.array(
            [read(DATA / f"I{j}-35.json")["requested"] for j in (1, 2)]
        )
        self.d = self.ends[1] - self.ends[0]
        self.u = self.d / np.linalg.norm(self.d)
        self.sections = []
        for tick in (35, 35.5, 36):
            knots = []
            for j, i in enumerate(self.ends, 1):
                r = read(DATA / f"I{j}-{tick}-check.json")["physical"]
                h = np.array(r["h"])
                knots.append(
                    {
                        "q": self.u @ i,
                        "i": i,
                        "h": (h + h.T) / 2,
                        "w": r["coenergy"],
                        "p": np.array(r["psi"]),
                        "tau": 0.0,
                        "slope": 0.0,
                    }
                )
            self.sections.append(Slice(self.u, knots))

    def state(self, tick, i):
        x = tick - 35.5
        z = i - self.ends[0]
        f = self.d @ z / (self.d @ self.d)
        require(
            abs(x) <= 0.5
            and -1e-12 <= f <= 1 + 1e-12
            and np.linalg.norm(z - f * self.d) < 1e-9,
            "outside matched patch",
        )
        return self._jet(tick, i)

    def _jet(self, tick, i):
        """Unrestricted formula for derivative probes only."""
        x = tick - 35.5
        v = [section.evaluate(i)[0] for section in self.sections]
        w, p, h = [
            a * 2 * x * (x - 0.5) + b * (1 - 4 * x * x) + c * 2 * x * (x + 0.5)
            for a, b, c in zip(*v, strict=True)
        ]
        t = (
            (v[2][0] - v[0][0]) + 4 * x * ((v[0][0] - v[1][0]) + (v[2][0] - v[1][0]))
        ) / STEP
        return w, p, h, t


def certificate():
    """Bound the polynomial on the entire segment, including between samples."""
    import math

    model = Patch()

    def inverse(n):
        return np.linalg.inv(
            [
                [math.comb(n, j) * x**j * (1 - x) ** (n - j) for j in range(n + 1)]
                for x in np.linspace(0, 1, n + 1)
            ]
        )

    # Along the segment each entry has current degree <=5 and angular degree <=2.
    a, b = inverse(5), inverse(2)
    samples = []
    for x in np.linspace(0, 1, 6):
        i = model.ends[0] + model.d * x
        row = []
        for t in [35, 35.5, 36]:
            _, _, h, tau = model.state(t, i)
            row.append([*h.ravel(), tau])
        samples.append(row)
    coeff = np.einsum("iu,jv,uvk->ijk", a, b, samples)
    h = coeff[:, :, :16].reshape(-1, 4, 4)
    return {
        "min_uh": np.linalg.eigvalsh(h).min() * 1e6,
        "min_nm": coeff[:, :, -1].min(),
        "max_nm": coeff[:, :, -1].max(),
        "basis_condition": np.linalg.cond(a) * np.linalg.cond(b),
    }
