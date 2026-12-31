"""A fixed linear inductor cannot convert energy for any pulse perturbation."""

import numpy as np
import pytest

from examples.converter.r59.screen import gradient


def test_stored_energy_is_not_converted_power():
    x = np.arange(30)
    g = np.tile(np.where((x >= 5) & (x < 20), 3, 0)[:, None], (1, 4))
    H = np.eye(4) * 0.001 + np.ones((4, 4)) * 0.0001
    current = np.tile((2 + np.sin(x))[:, None], (1, 4))
    old = np.roll(current, 1, axis=0)
    t = {
        "ns": x * 50,
        "gates": g,
        "matrix": np.tile(H[None], (len(x), 1, 1)),
        "amps": current,
        "prior_amps": old,
        "flux": current @ H,
        "prior_flux": old @ H,
    }
    c, s, _, edges = gradient(t, 100, 1250, 50)
    assert np.all(edges == 1) and np.all(abs(c) < 1e-7) and np.all(abs(s) > 1)
    g[7, 0] = 1
    with pytest.raises(ValueError, match="unchopped"):
        gradient(t, 100, 1250, 50)


def test_settled_ledger_and_coverage():
    import csv

    from examples.converter.r59.report import DEST, compare, read, within

    with (DEST / "ledger.csv").open() as f:
        ledger = list(csv.DictReader(f))
    data = read(DEST / "settled.json")
    a, b = data["windows"]
    for k in ("fine", "coarse"):
        assert within(compare(a[k], b[k]))
    for w in [a, b]:
        assert within(compare(w["fine"], w["coarse"]))
    for r in ledger:
        s = (a if r["through"] == "111" else b)[
            "fine" if r["step"] == "50" else "coarse"
        ]
        p = s["powers_w"]
        assert all(s["checks"].values())
        assert (
            abs(
                p["net_input"]
                - p["device"]
                - p["copper"]
                - p["stored_change"]
                - p["converted_torque"]
            )
            < 0.008
        )
        assert p["converted_torque"] - sum(
            float(r[k]) for k in ("iron_w", "laser_w", "drag_w")
        ) == pytest.approx(float(r["adjusted_w"]))
        assert float(r["adjusted_w"]) > 32000 and r["outside_fit"] == "True"
        for k in ["U", "L"]:
            assert max(s["devices"][k]["peak_a"]) < 116
            assert max(s["devices"][k]["rms_a"]) < 64
    assert all(
        within(x) for x in read(DEST / "refinement.json")["differences"].values()
    )
    with (DEST / "additional-checks.csv").open() as f:
        checks = list(csv.DictReader(f))
    assert len(checks) == 725
    assert all(
        c["verdict"] == "pass"
        and float(c["torque_equivalent_w"]) < 250
        and float(c["flux_wb_turn"]) < 0.001
        for c in checks
    )
