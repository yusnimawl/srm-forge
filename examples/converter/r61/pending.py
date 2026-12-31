"""Carry pending comparator edges across short placement intervals."""

import numpy as np

from .run import old


class Placement:
    def __init__(self, dt):
        self.dt = dt
        self.due = {}

    def crossing(self, gates, a, b, start, end):
        for k, gate in enumerate(gates):
            if gate == 0:
                self.due.pop(k, None)
                continue
            high = gate == 3
            level = old.CASE.limit - (not high)
            if k not in self.due and (b[k] >= level if high else b[k] <= level):
                already = a[k] >= level if high else a[k] <= level
                f = 0 if already else (level - a[k]) / (b[k] - a[k])
                t = start + f * (end - start)
                self.due[k] = int(np.ceil(t / self.dt - 1e-10)) * self.dt + (
                    200 if high else 600
                )
        if not self.due:
            return end, None
        t, k = min((t, k) for k, t in self.due.items())
        if t > end:
            return end, None
        if t <= start:
            raise ValueError("ambiguous placement order")
        del self.due[k]
        return t, k
