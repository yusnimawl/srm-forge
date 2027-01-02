"""Frozen before opening new labels. One tuple per coupled invocation."""

from .common import OUT, digest, read, require

SEED = 20270101
PER_FAMILY = (24, 12, 60)
FAMILIES = ((6, 4, 3), (8, 6, 4), (12, 8, 3), (16, 12, 4), (24, 16, 3))
NOMINAL = 14851.2
DOG = 14836.363636363634
# section, bus, rpm, retained rank, angular field stations
CASES = (
    ("H", 295, NOMINAL, 1, 52),
    ("F", 295, NOMINAL, 1, 52),
    ("E", 295, NOMINAL, 0, 62),
    ("O", 295, NOMINAL, 0, 52),
    ("F", 300, NOMINAL, 0, 52),
    ("F", 355, NOMINAL, 0, 52),
    ("H", 295, DOG, 0, 52),
    ("F", 295, DOG, 0, 52),
    ("H", 295, NOMINAL, 0, 104),
    ("F", 295, NOMINAL, 0, 104),
)


def key(data, case):
    section, bus, rpm, rank, n = case
    return digest(["coupled-1", data[section + "-7.0"], bus, float(rpm), n, rank, 1.0])


def check(data):
    require(
        {k: digest(v) for k, v in data.items()}
        == read(OUT / "pairs/prior.json")["registered"],
        "registered motors",
    )
    require(len({key(data, c) for c in CASES}) == 10, "duplicate")
