"""Two threads meshing at once give the same meshes as sequential builds."""
import threading

import numpy as np
import pytest

from conftest import make_8_6, make_12_8
from srmcore.mesh.static import build_static_mesh
from srmcore.model.design import Design, MeshSettings


def _same(a, b):
    for part in ("stator", "rotor"):
        pa, pb = getattr(a, part), getattr(b, part)
        assert np.array_equal(pa.nodes, pb.nodes)
        assert np.array_equal(pa.triangles, pb.triangles)
        assert np.array_equal(pa.region_ids, pb.region_ids)
    assert a.region_names == b.region_names


@pytest.mark.slow  # four screening meshes, about 33 s
def test_two_threads_mesh_like_sequential_builds():
    designs = [Design(machine=m(), mesh=MeshSettings(preset="screening"))
               for m in (make_8_6, make_12_8)]
    expected = [build_static_mesh(d) for d in designs]
    got: list = [None, None]
    errors: list = []

    def run(i):
        try:
            got[i] = build_static_mesh(designs[i])
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=run, args=(i,)) for i in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors, errors
    for e, g in zip(expected, got):
        _same(e, g)
