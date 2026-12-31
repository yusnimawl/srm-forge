"""Experimental symmetric P1 assembly for M01. No changes to the engine or caches."""

import numpy as np

from ..r5.plan import require


class TriangleMatrix:
    """Map six symmetric local entries per triangle to lower CSC storage."""

    def __init__(self, tri, free, n):
        self.free = free
        self.n = n
        indices = np.full(n, -1, dtype=np.int64)
        indices[free] = np.arange(len(free))
        local = indices[tri]
        a, b = np.tril_indices(3)
        x, y = local[:, a], local[:, b]
        row, col = np.maximum(x, y), np.minimum(x, y)
        size = len(free)
        # The final bin receives all terms at prescribed nodes.
        ids = np.where(col >= 0, col * size + row, size * size)
        keys, self.pos = np.unique(ids.ravel(), return_inverse=True)
        keys = keys[keys < size * size]
        self.row = keys % size
        self.col = keys // size
        self.a, self.b = a, b

    def assemble(self, entries):
        return np.bincount(self.pos, weights=entries.ravel())[: len(self.row)]


class Symmetric:
    def __init__(self, p):
        from cvxopt import cholmod, spmatrix

        from srmcore.materials.laws import LinearLaw
        from srmcore.physics.fem import p1_gradients

        self.problem = p
        self.n = len(p.nodes)
        self.free = np.setdiff1d(np.arange(self.n), p.dirichlet_nodes)
        self.groups = [
            (law, np.flatnonzero(p.element_law == j)) for j, law in enumerate(p.laws)
        ]
        self.linear = all(isinstance(law, LinearLaw) for law in p.laws)
        self.tri = p.triangles
        self.g, self.area = p1_gradients(p.nodes, self.tri)
        self.mat = m = TriangleMatrix(self.tri, self.free, self.n)
        self.base = np.einsum("eik,eik->ei", self.g[:, m.a], self.g[:, m.b])
        size = len(self.free)
        self.K = spmatrix(1.0, m.row, m.col, (size, size))
        offsets, rows, _ = self.K.CCS
        require(
            np.array_equal(np.asarray(rows).ravel(), m.row)
            and np.array_equal(
                np.diff(np.asarray(offsets).ravel()), np.bincount(m.col, minlength=size)
            ),
            "sparse order",
        )
        self.factor = cholmod.symbolic(self.K, uplo="L")

    def load(self):
        # Constant current density times integral of the nodal shape function.
        weights = self.area * self.problem.current_density() / 3
        return np.bincount(
            self.tri.ravel(), weights=np.repeat(weights, 3), minlength=self.n
        )

    def material(self, a):
        ga = np.einsum("eik,ei->ek", self.g, a[self.tri])
        b2 = np.einsum("ei,ei->e", ga, ga)
        nu, dnu = np.empty_like(b2), np.empty_like(b2)
        for law, idx in self.groups:
            nu[idx], dnu[idx] = law.nu_dnu(b2[idx])
        return np.column_stack((ga[:, 1], -ga[:, 0])), nu, dnu

    def residual(self, a, f):
        from srmcore.physics.fem import secant_residual

        _, nu, dnu = self.material(a)
        return secant_residual(self.g, self.area, self.tri, nu, a) - f, nu, dnu

    def solve_tangent(self, a, nu, dnu, rhs):
        from cvxopt import cholmod, matrix

        m = self.mat
        ga = np.einsum("eik,ei->ek", self.g, a[self.tri])
        gd = np.einsum("eik,ek->ei", self.g, ga)
        entries = (self.area * nu)[:, None] * self.base + (2 * self.area * dnu)[
            :, None
        ] * gd[:, m.a] * gd[:, m.b]
        self.K.V = matrix(m.assemble(entries))
        cholmod.numeric(self.K, self.factor)
        b = matrix(rhs[self.free])
        cholmod.solve(self.factor, b)
        ans = np.zeros_like(rhs)
        ans[self.free] = np.asarray(b).reshape(rhs[self.free].shape)
        return ans


def adapter():
    from srmcore.solvers.ngsolve_adapter import NgsolveAdapter

    class P1(NgsolveAdapter):
        def _bind(self, problem):
            self.system = Symmetric(problem)
            return self.system

        def sensitivity(self, problem, a):
            s = self.system
            require(s.problem is problem, "problem changed")
            _, nu, dnu = s.material(a)
            outputs = []
            for e in np.eye(len(problem.currents)):
                density = problem.with_currents(e).current_density()
                outputs.append(
                    np.bincount(
                        s.tri.ravel(),
                        weights=np.repeat(s.area * density / 3, 3),
                        minlength=s.n,
                    )
                )
            return s.solve_tangent(a, nu, dnu, np.column_stack(outputs))

    return P1()
