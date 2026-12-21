"""Finite-domain benchmark. Mass is known from CAD. Only power needs a surrogate."""

import numpy as np
from scipy.linalg import cho_factor, cho_solve
from scipy.spatial.distance import cdist
from scipy.special import ndtr
from scipy.stats import qmc

from examples.shape_lab.evolution import rank_and_distance
from srmapp.sizing.estimates import active_mass

LENGTHS = (55, 65, 75, 85, 95, 110, 130, 150, 170, 190)
FRACTIONS = (0.75, 0.875, 1.0)


def candidates(models):
    for name, model in models.items():
        for mm in LENGTHS:
            m = model.inputs.design.machine.model_copy(update={"stack_length": mm / 1000})
            for fraction in FRACTIONS:
                yield (name, mm, fraction), active_mass(m).total


def posterior(x, indices, values):
    """Standardized Gaussian process with a fixed Matern 5/2 kernel and small numerical nugget."""

    def kernel(a, b):
        r = np.sqrt(5.0) * cdist(a, b)
        return (1 + r + r * r / 3) * np.exp(-r)

    observed = x[indices]
    chol = cho_factor(kernel(observed, observed) + np.eye(len(indices)) * 1e-6)
    k = kernel(x, observed)
    mean = values.mean() + k @ cho_solve(chol, values - values.mean())
    variance = np.maximum(0, 1 - (k * cho_solve(chol, k.T).T).sum(axis=1))
    return mean, max(values.std(), 0.1) * np.sqrt(variance)


def improvement(mass, mean, sigma, seen, powers, bound):
    """Exact expected area gain in kg·kW for deterministic mass and Gaussian power."""
    result = np.zeros_like(mean, dtype=float)
    threshold = 0.0
    left = 0.0
    for i in [*np.argsort(mass[seen]), None]:
        right = bound if i is None else mass[seen[i]]
        width = np.maximum(0.0, right - np.maximum(left, mass))
        delta = mean - threshold
        z = delta / np.maximum(sigma, 1e-12)
        gain = delta * ndtr(z) + sigma * np.exp(-0.5 * z * z) / np.sqrt(2 * np.pi)
        result += width * np.maximum(0.0, gain)
        if i is not None:
            threshold = max(threshold, powers[i])
            left = right
    return result


def area(masses, powers, bound):
    order = np.argsort(masses)
    return float(np.diff(np.r_[masses[order], bound]) @ np.maximum.accumulate(powers[order]))


def benchmark(models, seed, budget=18, initial=6, bound=30.0):
    """Three strategies, identical initial observations, no access to untested power."""
    cases, masses = zip(*candidates(models))
    mass = np.asarray(masses)
    if bound <= mass.max() or not 2 <= initial <= budget <= len(cases):
        raise ValueError("invalid reference mass or trial budget")
    names = list(models)
    x = np.array(
        [[*(float(name == n) for n in names), (mm - 55) / 65, (f - 0.75) / 0.25] for name, mm, f in cases]
    )
    coords = np.array([[names.index(name), LENGTHS.index(mm), FRACTIONS.index(f)] for name, mm, f in cases])
    scale = coords.max(axis=0) + 1
    lhs = qmc.LatinHypercube(3, seed=seed).random(budget)
    rng = np.random.default_rng(seed)
    results = {}
    for method in ("latin", "bayes", "nsga"):
        seen, power, rows = [], [], []
        for step in range(budget):
            available = np.setdiff1d(np.arange(len(cases)), seen)
            if step < initial or method == "latin":
                goal = lhs[step]
            elif method == "bayes":
                mu, sd = posterior(x, seen, np.array(power))
                gain = improvement(mass, mu, sd, seen, power, bound)
                goal = None
                idx = available[gain[available].argmax()]
            else:
                rank, distance = rank_and_distance(np.c_[mass[seen], -np.array(power)])
                order = np.lexsort((-distance, rank))[:initial]
                parents = order[rng.integers(len(order), size=(2, 2)).min(axis=1)]
                a, b = coords[np.array(seen)[parents]]
                child = np.where(rng.random(3) < 0.5, a, b)
                j = rng.integers(3)
                child[j] = (child[j] + rng.choice([-1, 1])) % scale[j]
                goal = (child + 0.5) / scale
            if goal is not None:
                diff = (coords[available] + 0.5) / scale - goal
                idx = available[np.argmin((diff * diff).sum(axis=1))]
            name, mm, f = cases[idx]
            row = models[name].evaluate(mm, f)
            seen.append(int(idx))
            power.append(row["min_em_kw"])
            rows.append(
                {
                    "section": name,
                    "mm": mm,
                    "fraction": f,
                    "kg": masses[idx],
                    "kw": power[-1],
                    "area": area(mass[seen], np.array(power), bound),
                }
            )
        results[method] = rows
    return results


def grid_check(models, bound=30.0):
    """Exhaust the small comparison grid after the blind trials. Densify the top control search."""
    rows = []
    for (key, mm, f), kg in candidates(models):
        kw = models[key].evaluate(mm, f)["min_em_kw"]
        rows.append({"section": key, "mm": mm, "fraction": f, "kg": kg, "kw": kw})
    best = max(rows, key=lambda item: item["kw"])
    refined = models[best["section"]].evaluate(best["mm"], best["fraction"], fine=True)
    total = area(np.array([r["kg"] for r in rows]), np.array([r["kw"] for r in rows]), bound)
    return {"rows": rows, "area": total, "best": best, "dense": refined}
