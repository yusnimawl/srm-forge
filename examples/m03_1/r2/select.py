"""Targeted, outcome-independent selection. No use of reserved pools."""

from ..common import CACHE, batch, digest, read, require, save, sha, table, write
from .register import SEED

ORDER = (
    ("6/4", "survivor"),
    ("6/4", "near"),
    ("12/8", "survivor"),
    ("12/8", "deep"),
    ("8/6", "survivor"),
    ("6/4", "deep"),
    ("8/6", "near"),
    ("12/8", "near"),
)


def selection(rows):
    return [
        sorted(
            [
                r
                for r in rows
                if (r["family"], r["class"]) == slot and not r["exclusion"]
            ],
            key=lambda r: (-float(r["fixed_peak_bound_nm"]), digest([SEED, r["id"]])),
        )[:2]
        for slot in ORDER
    ]


def run(path):
    src = next(
        CACHE / r["label"]
        for r in read(CACHE / "ledger.json")["receipts"]
        if r["task"] == "r2.register" and r["status"] == "complete"
    )
    for f, h in read(src / "receipt.json")["outputs"].items():
        require(sha(src / f) == h, "snapshot")
    cases = read(src / "candidates.json")
    items = []
    for idx, group in enumerate(selection(table(src / "intervals.csv"))):
        require(group, "empty stratum")
        for j, r in enumerate(group):
            items.append(
                {
                    "slot": idx,
                    "fallback": j,
                    "id": r["id"],
                    "parent": r["parent"],
                    "variant": r["variant"],
                    "family": r["family"],
                    "class": r["class"],
                    "terminal": r["terminal"],
                    "stations": int(r["stations"]),
                    "eligibility": "targeted",
                    **cases[r["id"]],
                }
            )
    write(path / "requests.json", items)
    save(
        path / "frequency.csv",
        [
            {
                "family": f,
                "ratio": ratio,
                "rpm": ratio * 1326,
                "required_hz": ratio * 1326 * nr / 60,
                "limit_hz": 2780,
                "max_rpm_in_fit": 2780 * 60 / nr,
                "max_ratio_at_150": 2780 * 60 / (1326 * nr),
                "margin_hz": 2780 - ratio * 1326 * nr / 60,
            }
            for f, nr in (("16/12", 12), ("24/16", 16))
            for ratio in (12, 14, 100 / 7, 14.3, 15)
        ],
    )
    print([x["id"] for x in items if not x["fallback"]])


if __name__ == "__main__":
    run(batch())
