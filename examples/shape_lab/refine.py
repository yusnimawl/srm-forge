"""Repeat selected sections at finer angle spacing, always including the reference."""
import argparse
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import time

from .evolution import match
from .screen import evaluate
from .study import load_section, publish


def check(report, path, indices, samples, workers):
    if report["state"] != "finished" or samples <= report["samples"] or samples % 4 or workers < 1:
        raise ValueError("expected a finished sweep, more angles in multiples of four and positive workers")
    sections = report["sections"]
    if not sections or sections[0]["name"] != "Reference" or any(
        i < 0 or i >= len(sections) or sections[i]["status"] != "solved" for i in [0, *indices]
    ):
        raise ValueError("select solved sections, including the reference")
    models = {}
    for index in dict.fromkeys([0, *indices]):
        s = sections[index]
        key = s["key"]
        if key != f"section-{index:02}":
            raise ValueError("section file order changed")
        models[index] = load_section(path, s)
    checks = []
    for index, m in models.items():
        s = sections[index]
        key = s["key"]
        print(s["name"], flush=True)
        start = time.monotonic()
        row = evaluate(m, samples, workers, None)
        target = checks[0]["torque_nm"] if checks else row["torque_nm"]
        row.update(key=key, name=s["name"], samples=samples, elapsed_s=time.monotonic()-start,
                   matched=match(m, row, target, report["stacks"], report["rms_cap"]))
        checks.append(row)
    return checks


def annotate(sections, checks):
    """Leave every sweep metric at its original resolution. Add a separate note in the viewer."""
    by_key = {s["key"]: s for s in sections}
    for row in checks:
        s = by_key.get(row["key"])
        if s is None or s["name"] != row["name"]:
            raise ValueError("refinement does not match the section")
        label = "Finer sampling"
        notes = [n for n in s["notes"] if not n.startswith(label)]
        detail = " The air-gap mesh also changed." if row.get("divisions") != s.get("divisions") else ""
        if p := row.get("matched"):
            detail += (f" At {p['torque_nm']:.2f} N·m the finer estimate is {p['mass_kg']:.3f} kg, "
                       f"{p['stack_mm']:.2f} mm stack and {p['dc_w']+p['iron_w']:.0f} W DC plus iron.")
        s["notes"] = [*notes, f"{label} ({row['samples']} angles) gave {row['ripple']:.1%} torque ripple.{detail}"]


def publish_checks(path, original, report, checks):
    """Stage a complete batch on the same filesystem and replace the live report last."""
    annotate(report["sections"], checks)
    with TemporaryDirectory(dir=path.parent) as directory:
        stage = Path(directory)
        files = []
        for row in checks:
            name = f"{row['key']}-fine.json"
            (stage / name).write_text(json.dumps(row, allow_nan=False, indent=2))
            dest = path.parent / name
            if dest.exists():
                shutil.copyfile(dest, stage / (name + ".old"))
            files.append(dest)
        publish(report, stage / "report.json")
        if path.read_bytes() != original:
            raise ValueError("the sweep changed during refinement")
        replaced = []
        try:
            for dest in files:
                (stage / dest.name).replace(dest)
                replaced.append(dest)
            (stage / "report.json").replace(path)
        except BaseException:
            for dest in reversed(replaced):
                backup = stage / (dest.name + ".old")
                if backup.exists():
                    backup.replace(dest)
                else:
                    dest.unlink()
            raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("sections", type=int, nargs="+", help="zero-based section indices")
    parser.add_argument("--samples", type=int, default=56)
    parser.add_argument("--workers", type=int, default=1)
    args = parser.parse_args()
    original = args.report.read_bytes()
    report = json.loads(original)
    checks = check(report, args.report, args.sections, args.samples, args.workers)
    publish_checks(args.report, original, report, checks)


if __name__ == "__main__":
    main()
