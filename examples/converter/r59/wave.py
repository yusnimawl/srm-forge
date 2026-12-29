"""Full-resolution representative pitch plus every command and gate change in steady operation."""

import numpy as np

from ..r49.report import save
from ..r57.run import PITCH, START
from .refine import verified
from .report import DEST


def record():
    edges = []
    for dt in (100, 50):
        z = verified(147, dt)
        t = z["ns"]
        begin = np.searchsorted(t, START + 75 * PITCH, side="right")
        for key in ("duty", "gates"):
            for k, p in zip(
                *np.nonzero(np.diff(z[key][begin - 1 :], axis=0)), strict=True
            ):
                j = k + begin
                edges.append(
                    {
                        "step": dt,
                        "left_ns": t[j] - dt,
                        "phase": "ABCD"[p],
                        "signal": key,
                        "value": z[key][j, p],
                        "amps": z["prior_amps"][j, p],
                    }
                )
        if dt == 50:
            rows = []
            for j in range(np.searchsorted(t, START + 146 * PITCH), len(t)):
                r = {"ns": t[j], "nm": z["nm"][j], "stored_j": z["stored_j"][j]}
                for key in ("amps", "flux", "gates", "duty"):
                    r.update(
                        {
                            key + "_" + k: v
                            for k, v in zip("ABCD", z[key][j], strict=True)
                        }
                    )
                rows.append(r)
            save(DEST / "pitch.csv", rows)
        del z
    save(DEST / "edges.csv", edges)


if __name__ == "__main__":
    record()
