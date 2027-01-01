"""Publish only compact receipts, validated checkpoint identities and evidence hashes."""

from pathlib import Path

from ..r49.report import save
from . import drive as d
from .plan import CACHE, OUT, ROOT, TOTAL, persist, read, require, sha


def pack():
    cost = []
    total = 0.0
    for p in sorted(CACHE.glob("*/receipt.json"), key=lambda p: read(p)["base"]):
        row = read(p)
        require(
            row["base"] == total
            and row["status"] in {"complete", "stopped"}
            and row["seconds"] <= row["cap"],
            "receipt",
        )
        total += row["seconds"]
        cost.append(
            {
                **row,
                "args": " to ".join(map(str, row["args"])),
                "spent": round(total, 2),
            }
        )
    require(
        total <= TOTAL
        and cost[-1]["label"].startswith("report-")
        and cost[-1]["status"] == "complete",
        "coverage",
    )
    save(OUT / "cost.csv", cost)
    chunks = []
    for p in [
        *[d.folder_at(CACHE, j) for j in range(2, 211, 2)],
        *[CACHE / f"fine-{j:03}" for j in range(205, 211)],
    ]:
        path = p / "completed.json"
        meta = read(path)
        trace = {f"dt_{dt}": sha(p / f"{dt}.npz") for dt in d.STEPS}
        require(
            all(trace[f"dt_{dt}"] == meta[str(dt)]["sha"] for dt in d.STEPS), "archive"
        )
        chunks.append(
            {"chunk": p.name, "stop_ns": meta["stop"], "checkpoint": sha(path), **trace}
        )
    save(OUT / "archive.csv", chunks)
    paths = [
        *Path(__file__).parent.glob("*.py"),
        Path(__file__).with_name("pulse.c"),
        ROOT / "tests/app/test_m02_receiving.py",
    ]
    persist(
        OUT / "manifest.json",
        {
            "code": {str(p.relative_to(ROOT)): sha(p) for p in sorted(paths)},
            "artifacts": {
                p.name: sha(p)
                for p in sorted(OUT.iterdir())
                if p.is_file() and p.name not in {"README.md", "manifest.json"}
            },
            "ceiling_s": TOTAL,
            "charged_s": round(total, 2),
            "physical_acceptance": "open",
        },
    )


if __name__ == "__main__":
    pack()
