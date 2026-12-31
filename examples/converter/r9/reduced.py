"""Variational reduction using the full nonlinear integration rule."""

import numpy as np

from ..r5.plan import SCALE, STEP, require


def solve(terms, K, F, i, initial):
    """Minimize stored energy less coil work, with a line search on the gradient."""
    source = F @ i
    x = initial.copy()

    def evaluate(x, full):
        g = K @ x - source
        h = K.copy()
        energy = 0.5 * x @ (K @ x)
        for law, area, B in terms:
            b = B @ x
            b2 = np.einsum("ij,ij->i", b, b)
            nu, dnu = law.nu_dnu(b2)
            d = np.einsum("ija,ij->ia", B, b)
            g += d.T @ (area * nu)
            if full:
                flat = B.reshape(-1, len(x))
                h += flat.T @ (flat * np.repeat(area * nu, 2)[:, None]) + d.T @ (
                    d * (2 * area * dnu)[:, None]
                )
                energy += area @ law.energy_density(np.sqrt(b2))
        return np.linalg.norm(g), g, h, energy

    for j in range(50):
        res, g, h, w = evaluate(x, True)
        np.linalg.cholesky(h)
        if res <= 1e-10 * max(1.0, np.linalg.norm(source)):
            return x, x @ source - w, F.T @ x, F.T @ np.linalg.solve(h, F), res, j
        step = np.linalg.solve(h, g)
        for n in range(21):
            trial = x - step * 2.0 ** (-n)
            if evaluate(trial, False)[0] < res:
                x = trial
                break
        else:
            raise ValueError("line search stalled")
    raise ValueError("no convergence")


def gradients(nodes, tris, V):
    from srmcore.physics.fem import p1_gradients

    g, area = p1_gradients(nodes, tris)
    return np.einsum("eik,eij->ekj", g, V[tris]), area


def stiffness(B, area, nu):
    flat = B.reshape(-1, B.shape[-1])
    return flat.T @ (flat * np.repeat(area * nu, 2)[:, None])


class Reduced:
    def __init__(self, ctx, root, labels):
        from srmcore.materials.laws import LinearLaw
        from srmcore.mesh.machine import mesh_at_angle
        from srmcore.physics.build import machine_problem
        from srmcore.post.quantities import incremental_inductance

        mesh, design, _ = ctx
        self.mesh = mesh
        p = machine_problem(mesh_at_angle(mesh, 0.0), design)
        cols = []
        for label in labels:
            with np.load(root / (label + ".npz")) as file:
                cols.append(file["V"])
        basis = np.column_stack(cols)
        self.V, R = np.linalg.qr(basis / np.linalg.norm(basis, axis=0))
        require(np.min(abs(np.diag(R))) > 1e-10, "rank")
        self.K = np.zeros((len(R), len(R)))
        self.terms = []
        self.F = incremental_inductance(p, self.V).T * SCALE["k"]
        self.depth = p.depth
        domain = np.arange(p.band.elements[0])
        for k, law in enumerate(p.laws):
            idx = domain[p.element_law[domain] == k]
            B, area = gradients(p.nodes, p.triangles[idx], self.V)
            if isinstance(law, LinearLaw):
                self.K += stiffness(B, area * p.depth, law.nu)
            else:
                self.terms.append((law, area * p.depth, B))

    def band(self, theta):
        from srmcore.materials.laws import VACUUM
        from srmcore.mesh.machine import mesh_at_angle

        m = mesh_at_angle(self.mesh, theta)
        b = m.triangles[m.band_rows]
        V = self.V

        def matrix(a):
            nodes = m.nodes.copy()
            c, s = np.cos(a), np.sin(a)
            nodes[m.n_stator_nodes :] = nodes[m.n_stator_nodes :] @ np.array(
                [[c, s], [-s, c]]
            )
            B, area = gradients(nodes, b, V)
            return stiffness(B, area * self.depth, VACUUM.nu)

        eps = 1e-6
        return matrix(0), (matrix(eps) - matrix(-eps)) / (2 * eps)

    def state(self, tick, i, initial=None):
        air, D = self.band(tick * STEP)
        x, w, p, H, res, n = solve(
            self.terms,
            self.K + air,
            self.F,
            i,
            np.zeros(len(self.K)) if initial is None else initial,
        )
        end = SCALE["k"] ** 2 * SCALE["end_h"]
        return {
            "psi": p + end * i,
            "h": H + end * np.eye(4),
            "joule": w + end * (i @ i) / 2,
            "nm": -0.5 * x @ D @ x,
            "residual": res,
            "iterations": n,
        }, x
