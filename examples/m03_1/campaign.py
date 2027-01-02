"""Launch sequential monitored points with a fresh wall clock per request."""

import sys

from .common import CACHE, read, require
from .pairs import next_case
from .registration import CASES
from .run import main


def campaign(stop):
    require(0 < stop <= len(CASES), "registered range")
    start = next_case(read(CACHE / "ledger.json"))
    for i in range(start, stop):
        main("pairs", 2200 if CASES[i][-1] == 104 else 1500)


if __name__ == "__main__":
    campaign(int(sys.argv[1]))
