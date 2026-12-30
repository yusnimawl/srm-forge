"""Losslessly reference duplicate trace bytes in the final verified NPZ."""

import hashlib
import os
from pathlib import Path
from zipfile import ZIP_STORED, ZipFile

from .check import DEST, digest, end_ns, persist, read, require, sha


def identity(path):
    stamp = path.parent.name
    step = path.stem.split("-")[-1]
    meta = read(path.parent / f"{stamp}-{step}.json")
    require(
        digest(meta) == read(path.parent / "completed.json")[step]
        and all(meta["summary"]["checks"].values()),
        "unverified trace",
    )
    return meta["trace"]


def parts(path):
    with ZipFile(path) as z:
        rows = z.infolist()
        require(all(row.compress_type == ZIP_STORED for row in rows), "raw trace only")
        return {
            row.filename: (row.header_offset + 512, row.file_size - 512)
            for row in rows
            if row.file_size > 512
        }


def recipe(path, base):
    cursor = 0
    chunks = []
    anchor = parts(base)
    with path.open("rb") as f:
        for key, (pos, size) in parts(path).items():
            other, length = anchor[key]
            require(size <= length and pos >= cursor, "range")
            chunks.append([f.read(pos - cursor).hex(), other, size])
            cursor = pos + size
            f.seek(cursor)
        return {"parts": chunks, "tail": f.read().hex()}


def rebuild(data, base, output=None):
    h = hashlib.sha256()

    def emit(block):
        h.update(block)
        if output is not None:
            output.write(block)

    with base.open("rb") as f:
        for head, pos, n in data["parts"]:
            emit(bytes.fromhex(head))
            f.seek(pos)
            while n:
                buf = f.read(min(2**20, n))
                require(bool(buf), "short anchor")
                emit(buf)
                n -= len(buf)
        emit(bytes.fromhex(data["tail"]))
    require(h.hexdigest() == data["sha256"], "nonidentical trace")


def archive(j, step, commit=False):
    require(j in range(213, 240, 3) and step in (50, 100), "cache scope")
    path = DEST / str(end_ns(j)) / f"trace-{step}.npz"
    base = DEST / str(end_ns(282)) / path.name
    side = path.with_suffix(".prefix.json")
    require(
        base.is_file() and not base.is_symlink() and sha(base) == identity(base),
        "anchor",
    )
    h = identity(path)
    if not side.exists():
        require(not path.is_symlink() and sha(path) == h, "source")
        data = {**recipe(path, base), "sha256": h, "anchor": identity(base)}
        rebuild(data, base)
        persist(side, data)
    saved = read(side)
    require(saved["sha256"] == h and saved["anchor"] == identity(base), "identity")
    rebuild(saved, base)
    if commit and path.exists():
        require(not path.is_symlink() and sha(path) == h, "changed")
        for item in (side, base, side.parent, base.parent):
            fd = os.open(item, os.O_RDONLY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
        path.unlink()
    return side


def unpack(path, destination):
    data = read(path.with_suffix(".prefix.json"))
    anchor = DEST / str(end_ns(282)) / path.name
    require(
        data["sha256"] == identity(path) and data["anchor"] == identity(anchor),
        "identity",
    )
    with Path(destination).open("xb") as f:
        rebuild(data, anchor, f)


if __name__ == "__main__":
    import sys

    for j in range(213, 240, 3):
        for dt in (100, 50):
            archive(j, dt, sys.argv[1:] == ["--pack"])
        print(j, "verified", flush=True)
