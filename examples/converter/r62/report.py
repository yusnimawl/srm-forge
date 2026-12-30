"""Read the accepted first 12 pitches at 150 A, keeping the motor clock absolute."""

import shutil

from ..r60.report import export
from .run import BASE, DEST, FOLDER, checked

if __name__ == "__main__":
    d = BASE / "m01-r62"
    with checked():
        export(DEST, d, FOLDER / "margin-23", 150)
    shutil.copyfile(FOLDER / "margin-23/receipt.json", d / "receipt.json")
    for name in (
        "ledger.csv",
        "iron.csv",
        "coverage.json",
        "offsets.csv",
        "receipt.json",
    ):
        shutil.copyfile(
            FOLDER / "debit150-24" / name,
            d / ("loss-receipt.json" if name == "receipt.json" else name),
        )
