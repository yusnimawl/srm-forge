"""Second registration shares both budgets with the original study."""

from ..common import CACHE, OUT, digest, read, require, save

DEST = OUT / "r2"
WORK = CACHE / "r2"
PIN = "b1e1b7bdc42a26194123d75b474d1b248510395e"


def field(rows):
    return round(
        sum(r["seconds"] for r in rows if r["task"] in {"pairs", "r2.field"}), 3
    )


def preflight(data, task, cap):
    rows = data["receipts"]
    require(
        len(rows) >= 25
        and rows[24]["label"] == "batch-024-reduce"
        and round(sum(x["seconds"] for x in rows[:25]), 3) == 5288.623
        and field(rows[:25]) == 4034.210,
        "original receipts",
    )
    require(field(rows) <= 14000, "field budget")
    if task == "r2.field":
        require(
            0 < cap <= 2200
            and field(rows) + cap <= 14000
            and data["spent"] + cap + 3000 <= 21600,
            "field reservation",
        )
    elif task != "r2.report":
        require(data["spent"] + cap + 3000 <= 21600, "validation reserve")


def export():
    data = read(CACHE / "ledger.json")
    rows = data["receipts"]
    require(all(read(CACHE / r["label"] / "receipt.json") == r for r in rows), "ledger")
    save(
        DEST / "cost.csv",
        [
            {
                k: digest(r[k]) if isinstance(r[k], dict) else r[k]
                for k in (
                    "base",
                    "cap",
                    "label",
                    "task",
                    "seconds",
                    "status",
                    "inputs",
                    "outputs",
                    "peak_kib",
                )
            }
            | {
                "read_pauses": r.get("read_pauses", 0),
                "experiment": r.get("experiment", ""),
            }
            for r in rows
        ],
    )
    print(data["spent"], field(rows))


if __name__ == "__main__":
    export()
