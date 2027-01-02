"""One bounded process group, charged on success, failure and retry."""

import contextlib
import fcntl
import os
import resource
import shutil
import signal
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

from .common import BASE, CACHE, OLD, OUT, PIN, ROOT, TOTAL, read, require, sha, write


def capacity(used, cap):
    require(0 <= used and 0 < cap <= 8500 and used + cap <= TOTAL, "budget")


def swap():
    return [
        s for s in Path("/proc/vmstat").read_text().splitlines() if s.startswith("pswp")
    ]


def guard(paths):
    events = swap()
    thermal = next(
        t.parent / "temp"
        for t in Path("/sys/class/thermal").glob("thermal_zone*/type")
        if t.read_text().strip() == "x86_pkg_temp"
    )
    counters = list(
        Path("/sys/devices/system/cpu").glob(
            "cpu*/thermal_throttle/package_throttle_count"
        )
    )
    initial = [x.read_text() for x in counters]

    def check():
        require(not any((p / "pause").exists() for p in paths), "pause")
        require(shutil.disk_usage(CACHE).free >= 60e9, "disk")
        require(
            int(thermal.read_text()) < 96000
            and initial == [x.read_text() for x in counters],
            "temperature",
        )
        require(
            int(Path("/proc/meminfo").read_text().split("MemAvailable:")[1].split()[0])
            >= 5000000
            and swap()[1] == events[1],
            "memory or swap",
        )
        with contextlib.closing(
            sqlite3.connect(
                (BASE / "srmweb.db").as_uri() + "?mode=ro", uri=True, timeout=0.2
            )
        ) as db:
            require(
                not db.execute(
                    "SELECT 1 FROM jobs WHERE status IN ('running','queued') LIMIT 1"
                ).fetchone(),
                "service queue",
            )

        return swap()[0]

    return check


def locks(stack):
    paths = [
        CACHE,
        BASE / "runs/bike-full",
        BASE / "runs/drive-lab/block-a-aa93e75",
        *[OLD / "runs" / k for k in ("map1", "shift-14708", "h-18961p8-phase", "m02")],
        *sorted((OLD / "runs").glob("m01-r*")),
    ]
    for p in paths:
        lock = p / ("lock" if p.name in {"bike-full", "m01-r1"} else "run.lock")
        if not lock.exists() and p.name.startswith("m01-r") and p.name != "m01-r1":
            continue
        f = stack.enter_context(lock.open("a" if p == CACHE else "r"))
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    return guard(paths)


def main(task, cap):
    require(
        task
        in {
            "identity",
            "transport",
            "audit",
            "profile",
            "sample",
            "pairs",
            "reduce",
            "r2.register",
            "r2.select",
            "r2.field",
            "r2.report",
            "r2.validate",
        }
        and "pytest" not in sys.modules
        and "PYTEST_CURRENT_TEST" not in os.environ,
        "task",
    )
    require(
        os.sched_getaffinity(0) <= set(range(8, 16))
        and ROOT != BASE
        and os.getcwd() == str(ROOT)
        and all(
            os.environ.get(k) == "1"
            for k in ["OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS"]
        ),
        "allocation",
    )
    CACHE.mkdir(exist_ok=True)
    with contextlib.ExitStack() as stack:
        check = locks(stack)
        quiet = check()
        ledger = CACHE / "ledger.json"
        if not ledger.exists():
            require(not list(CACHE.glob("batch-*")), "lost receipts")
            write(ledger, {"pin": PIN, "ceiling": TOTAL, "spent": 0, "receipts": []})
        a = read(ledger)
        require(
            a["pin"] == PIN
            and a["ceiling"] == TOTAL
            and not a.get("closed")
            and all(
                r["status"] in {"complete", "stopped"}
                and read(CACHE / r["label"] / "receipt.json") == r
                for r in a["receipts"]
            )
            and round(sum(r["seconds"] for r in a["receipts"]), 3) == a["spent"],
            "unreconciled ledger",
        )
        capacity(a["spent"], cap)
        if task.startswith("r2."):
            from .r2.cost import preflight

            preflight(a, task, cap)
        if task == "r2.field":
            from .r2.limits import validate_task

            validate_task(a["receipts"], os.environ["R2_CASE"], cap)
        path = CACHE / f"batch-{len(a['receipts']):03}-{task}"
        path.mkdir()
        inputs = [
            *Path(__file__).parent.glob("*.py"),
            *Path(__file__).parent.glob("r2/*.py"),
            *(OUT / "r2").glob("*.json"),
            *(OUT / "r2").glob("*.md"),
            *OUT.glob("*.json"),
            *OUT.glob("*.csv"),
        ]
        record = {
            "task": task,
            "label": path.name,
            "cap": cap,
            "base": a["spent"],
            "status": "reserved",
            "inputs": {str(p.relative_to(ROOT)): sha(p) for p in inputs},
        }
        if task == "r2.field":
            record["experiment"] = os.environ["R2_CASE"]
        a["receipts"].append(record)
        a["spent"] += cap
        write(ledger, a)
        write(path / "reservation.json", record)
        start = time.monotonic()
        process = None
        pauses = 0
        ok = False
        try:
            process = subprocess.Popen(
                [sys.executable, "-m", "examples.m03_1." + task],
                env={**os.environ, "M03_BATCH": str(path)},
                start_new_session=True,
            )
            paused = None
            while process.poll() is None:
                current = check()
                now = time.monotonic()
                if current != quiet:
                    if paused is None:
                        os.killpg(process.pid, signal.SIGSTOP)
                        paused = now
                        pauses += 1
                    quiet, changed = current, now
                if paused is not None:
                    require(now - paused < 60, "sustained swap")
                    if now - changed >= 8:
                        os.killpg(process.pid, signal.SIGCONT)
                        paused = None
                require(
                    time.monotonic() - start < cap - 3 and a == read(ledger),
                    "timeout or drift",
                )
                with contextlib.suppress(subprocess.TimeoutExpired):
                    process.wait(timeout=0.4)
            require(check() == quiet, "swap at exit")
            require(process.returncode == 0, "worker")
            ok = True
        finally:
            if process and process.poll() is None:
                os.killpg(process.pid, signal.SIGTERM)
                try:
                    process.wait(timeout=1)
                except subprocess.TimeoutExpired:
                    os.killpg(process.pid, signal.SIGKILL)
                    process.wait()
            require(a == read(ledger), "ledger drift")
            record.update(
                seconds=round(time.monotonic() - start + 0.001, 3),
                read_pauses=pauses,
                peak_kib=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
                status="complete" if ok else "stopped",
                outputs={
                    p.name: sha(p)
                    for p in path.iterdir()
                    if p.is_file() and p.name != "reservation.json"
                },
            )
            a["spent"] = round(record["base"] + record["seconds"], 3)
            write(path / "receipt.json", record)
            write(ledger, a)
            print(
                path.name, record["status"], record["seconds"], a["spent"], flush=True
            )


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]))
