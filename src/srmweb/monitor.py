"""Read-only server monitor: cgroup v2 files, /proc and statvfs. It starts no process.

Every /proc and /sys path is under `root`, so tests pass a fake tree."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path("/")


def _text(path: Path) -> str | None:
    try:
        return path.read_text().strip()
    except OSError:
        return None


def _num(path: Path) -> int | None:
    """An integer file; the text `max` and a missing file read as None."""
    text = _text(path)
    try:
        return None if text is None else int(text)
    except ValueError:
        return None


def _keyed(path: Path) -> dict[str, int]:
    out: dict[str, int] = {}
    for line in (_text(path) or "").splitlines():
        key, _, value = line.partition(" ")
        if value.strip().isdigit():
            out[key] = int(value)
    return out


def own_cgroup(root: Path) -> Path | None:
    for line in (_text(root / "proc/self/cgroup") or "").splitlines():
        if line.startswith("0::"):
            path = root / "sys/fs/cgroup" / line[3:].lstrip("/")
            return path if path.is_dir() else None
    return None


def read_unit(path: Path) -> dict | None:
    current = _num(path / "memory.current")
    if current is None:
        return None
    events = _keyed(path / "memory.events")
    stat = _keyed(path / "memory.stat")
    return {
        "name": path.name, "memory_bytes": current,
        "anon_bytes": stat.get("anon"), "file_bytes": stat.get("file"),
        "memory_peak_bytes": _num(path / "memory.peak"),
        "memory_high_bytes": _num(path / "memory.high"), "memory_max_bytes": _num(path / "memory.max"),
        "soft_hits": events.get("high"), "hard_hits": events.get("max"), "oom_kills": events.get("oom_kill"),
        "swap_bytes": _num(path / "memory.swap.current"), "swap_max_bytes": _num(path / "memory.swap.max"),
        "cpu_usage_usec": _keyed(path / "cpu.stat").get("usage_usec"),
    }


def read_units(root: Path) -> list[dict]:
    own = own_cgroup(root)
    if own is None:
        return []
    units = []
    first = read_unit(own)
    if first is not None:
        units.append({**first, "own": True})
    for sibling in sorted(own.parent.iterdir()):
        if sibling == own or sibling.suffix not in (".service", ".scope") or not sibling.is_dir():
            continue
        if _num(sibling / "memory.high") is None and _num(sibling / "memory.max") is None:
            continue
        unit = read_unit(sibling)
        if unit is not None:
            units.append({**unit, "own": False})
    return units


def read_machine(root: Path) -> dict:
    mem = {}
    for line in (_text(root / "proc/meminfo") or "").splitlines():
        key, _, rest = line.partition(":")
        mem[key] = int(rest.split()[0]) * 1024
    load = (_text(root / "proc/loadavg") or "0 0 0").split()
    stat = (_text(root / "proc/stat") or "").splitlines()
    return {
        "memory_total_bytes": mem.get("MemTotal", 0), "memory_available_bytes": mem.get("MemAvailable", 0),
        "swap_total_bytes": mem.get("SwapTotal", 0), "swap_free_bytes": mem.get("SwapFree", 0),
        "load_1m": float(load[0]), "load_5m": float(load[1]), "load_15m": float(load[2]),
        "cpus": sum(1 for ln in stat if ln.startswith("cpu") and ln[3:4].isdigit()),
    }


def read_disks(paths: dict[str, Path], stops: dict[str, int]) -> list[dict]:
    groups: dict[int, dict] = {}
    for label, path in paths.items():
        probe = path
        try:
            while True:
                try:
                    dev = os.stat(probe).st_dev
                    break
                except FileNotFoundError:
                    if probe == probe.parent:
                        raise
                    probe = probe.parent
            if dev not in groups:
                vfs = os.statvfs(probe)
                groups[dev] = {"labels": [], "paths": [], "free_bytes": vfs.f_bavail * vfs.f_frsize,
                               "total_bytes": vfs.f_blocks * vfs.f_frsize, "stop_bytes": None}
        except OSError:
            continue  # an unreadable path (permissions) drops that label rather than failing the route
        g = groups[dev]
        g["labels"].append(label)
        g["paths"].append(str(path))
        if label in stops:
            g["stop_bytes"] = max(stops[label], g["stop_bytes"] or 0)
    return list(groups.values())
