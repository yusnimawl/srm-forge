import hashlib
from io import BytesIO

import numpy as np
import pytest

from examples.converter.r63.pack import rebuild, recipe


def test_trace_prefix_exact_or_refuse(tmp_path):
    first, last = [tmp_path / name for name in ("first.npz", "last.npz")]
    x = np.arange(1024)
    np.savez(first, ns=x[:256], history=x[:512], small=x[:3])
    np.savez(last, ns=x, history=x, small=x[:3])
    data = {
        **recipe(first, last),
        "sha256": hashlib.sha256(first.read_bytes()).hexdigest(),
    }
    b = BytesIO()
    rebuild(data, last, b)
    assert b.getvalue() == first.read_bytes()
    np.savez(last, ns=x + 1, history=x, small=x[:3])
    with pytest.raises(ValueError, match="nonidentical"):
        rebuild(data, last)
