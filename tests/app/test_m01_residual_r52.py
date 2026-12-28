"""The native residual uses the same B-H data and tails as the library."""

import shutil

import numpy as np
import pytest

from examples.converter.r52.profile import compile_residual, evaluate
from srmcore.materials.laws import library_law


@pytest.mark.skipif(shutil.which("gcc") is None, reason="native diagnostic")
def test_native_material_knots_small_signal_and_tail(tmp_path):
    law = library_law("10JNEX900")
    x = np.r_[0, 1e-7, 1e-5, law._spline.x, np.linspace(0.0001, 5, 8192)] ** 2
    nu = np.empty_like(x)
    dn = np.empty_like(x)
    evaluate(compile_residual(tmp_path), law, np.arange(len(x)), x, nu, dn)
    a, b = law.nu_dnu(x)
    np.testing.assert_allclose(nu, a, rtol=1e-12)
    np.testing.assert_allclose(dn, b, rtol=1e-11, atol=1e-7)
