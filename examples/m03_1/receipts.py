"""Export compact receipts without local paths or caches."""

from .common import CACHE, OUT, digest, read, require, save


def export():
    data = read(CACHE / "ledger.json")
    rows = []
    for r in data["receipts"]:
        require(r == read(CACHE / r["label"] / "receipt.json"), "receipt")
        rows.append(
            {
                k: digest(v) if isinstance(v, dict) else v
                for k, v in r.items()
                if k != "read_pauses"
            }
            | {"read_pauses": r.get("read_pauses", 0)}
        )
    save(OUT / "cost.csv", rows)
    print(data["spent"])


if __name__ == "__main__":
    export()
