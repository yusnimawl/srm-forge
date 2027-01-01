"""After confirming no group remains, charge the entire interrupted reservation."""

import contextlib
import sys

from .common import CACHE, read, require, write
from .run import locks


def recover(label):
    with contextlib.ExitStack() as stack:
        locks(stack)()
        ledger = CACHE / "ledger.json"
        data = read(ledger)
        last = data["receipts"][-1]
        path = CACHE / last["label"]
        require(
            last["label"] == label
            and last["status"] == "reserved"
            and last == read(path / "reservation.json")
            and last["base"] + last["cap"] == data["spent"]
            and not (path / "receipt.json").exists(),
            "reservation",
        )
        last.update(status="stopped", seconds=last["cap"], peak_kib=None, outputs={})
        write(path / "receipt.json", last)
        write(ledger, data)


if __name__ == "__main__":
    recover(sys.argv[1])
