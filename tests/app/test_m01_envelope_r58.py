import csv

from examples.converter.r48.plan import BASE, digest, read
from examples.converter.r57.run import PITCH, START


def test_envelope_registration():
    dest = BASE / "m01-r58"
    a = read(dest / "envelope-freeze.json")
    with (dest / "extrema.csv").open() as f:
        b = list(csv.DictReader(f))
    assert len(a) == len(b) == 107
    assert {(q["dt"], q["block"]) for q in a} == {
        (d, j) for d in [50, 100] for j in range(4)
    }
    for q, r in zip(a, b, strict=True):
        assert digest(q["prediction"]) == q["sha256"]
        assert q["label"] == r["id"] and r["verdict"] == "pass"
        assert (
            float(r["flux_wb_turn"]) < 0.001 and float(r["torque_equivalent_w"]) < 250
        )


def test_registered_windows_cover_clock():
    for j in (75, 111):
        assert (
            len({int(((START + k * PITCH) % 50000) // 2500) for k in range(j, j + 36)})
            == 20
        )
