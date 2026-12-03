"""Rule R2: the rated iron-loss factor from measured iron-and-other loss with the model's AC copper taken out.

Reads the JSON records of examples/kiyota_losses_check.py and examples/materu_losses_check.py (no srmcore import) and
writes docs/validation/iron_factor_rederive.json.

    python tools/iron_factor.py --kiyota A.json B.json --materu M.json [--urgera U.json] --json OUT.json
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
RECORD = ROOT / "docs/validation/iron_factor_rederive.json"
SINGLE_NODES = (1500.0, 2780.0)
CONTINUOUS_NODES = (1740.0, 2780.0)
SINGLE, CONTINUOUS = "single pulse", "continuous"
# The constants of srmapp.cooling before this derivation.
OLD_CURVES = dict(single=((1500.0, 3.3), (2780.0, 7.0)), continuous=((1740.0, 10.9), (2780.0, 13.0)))
RULE = ("Per stroke: ratio = (measured iron-and-other + stray add-back - model AC copper, low estimate) / model iron. "
        "Node f_k = largest ratio over every machine and variant in (f_(k-1), f_k], rounded up to 0.1, per conduction "
        "mode; linear between nodes, held outside; a continuous stroke takes the larger of both curves.")
RULE_PER_MACHINE = (
    RULE.split(" Node f_k")[0] + " Single-pulse nodes sit at each machine's measured frequency: Materu's "
    "highest single-pulse frequency, then the distinct Kiyota single-pulse frequencies, so a "
    "low-frequency machine does not set the value at higher frequency. Bands are half-open "
    "(previous node, node], the first (0, first node]; each node = largest corrected ratio in its "
    "band over every machine, yoke and variant, rounded up to 0.1; every point lies in exactly one "
    "band. Within one machine family (Kiyota yokes are one) the factor does not fall with "
    "frequency: a node whose band is set by the same family as the previous node takes the larger of "
    "its own value and the previous node's (recorded in `held`), in both the single-pulse and the "
    "continuous curve; a drop between machines (Materu to Kiyota) is allowed. Continuous nodes "
    "(1740, 2780) Hz as in the other curves; linear between nodes, held outside; a continuous "
    "stroke takes the larger of both curves.")
AC_COPPER_BAND = ("exact Bessel proximity, not the low-frequency limit", "no proximity in the end turns (2 x stack only)",
                  "no circulating current between the parallel strands",
                  "the 2D field is a few % low (M5d flux deficit), which lowers B^2",
                  "Kiyota torque stroke: model RMS current at or below the measured one at (a) and (b)")
STRAY = ("Kiyota subtracts DC copper and mechanical loss only, so stray stays in its iron-and-other and nothing is "
         "added or removed. Materu assumed stray at 6 % of the total and subtracted it; it is added back so both "
         "machines measure the same quantity, because the thermal model has no stray heat term.")


@dataclass(frozen=True)
class Point:
    machine: str
    family: str
    name: str
    variant: str
    f_hz: float
    conduction: str
    measured_w: float
    stray_addback_w: float
    ac_low_w: float
    ac_lf_w: float
    model_iron_w: float
    ratio_raw: float
    ratio: float


def round_up(x: float) -> float:
    return math.ceil(round(10 * x, 9)) / 10


def corrected_ratio(measured_w: float, stray_addback_w: float, ac_low_w: float, model_iron_w: float) -> float:
    """(measured + stray add-back - AC copper) / model iron; ValueError when the AC copper exceeds the rest."""
    iron_other = measured_w + stray_addback_w - ac_low_w
    if iron_other <= 0:
        raise ValueError(f"AC copper {ac_low_w} W is not below the measured {measured_w + stray_addback_w} W")
    return iron_other / model_iron_w


def curve(points: list[Point], conduction: str, nodes: tuple[float, ...]) -> tuple[tuple[float, float], ...]:
    """Node f_k takes round_up(max ratio) of the `conduction` points in (f_{k-1}, f_k] (f_0 = 0); ValueError on an
    empty band or a point above the last node."""
    sel = [p for p in points if p.conduction == conduction]
    if (above := [p for p in sel if p.f_hz > nodes[-1]]):
        raise ValueError(f"{conduction} points above {nodes[-1]} Hz: {[(p.machine, p.name) for p in above]}")
    out, lo = [], 0.0
    for f in nodes:
        band = [p.ratio for p in sel if lo < p.f_hz <= f]
        if not band:
            raise ValueError(f"no {conduction} point in ({lo}, {f}] Hz")
        out.append((f, round_up(max(band))))
        lo = f
    return tuple(out)


def _factor(curves: tuple, f: float) -> float:
    return float(np.interp(f, *zip(*curves)))


def uncovered(points: list[Point], single, continuous) -> list[Point]:
    """Points whose ratio is above the factor at their frequency (np.interp held outside; continuous takes the max of
    both curves), as srmapp.cooling.k_iron_hi computes it."""
    bad = []
    for p in points:
        k = _factor(single, p.f_hz)
        if p.conduction == CONTINUOUS:
            k = max(k, _factor(continuous, p.f_hz))
        if p.ratio > k + 1e-9:
            bad.append(p)
    return bad


def _point(machine, family, name, variant, f, conduction, measured, stray, c, model) -> Point:
    raw = measured / model
    return Point(machine, family, name, variant, f, conduction, measured, stray, c["ac_copper_low_w"], c["ac_copper_lf_w"],
                 model, raw, corrected_ratio(measured, stray, c["ac_copper_low_w"], model))


def kiyota_points(path: Path, machine: str) -> list[Point]:
    out = []
    for row in json.loads(Path(path).read_text())["points"]:
        for variant in ("torque", "current"):
            c = row.get(variant)
            if c is not None:
                out.append(_point(machine, "kiyota", row["name"], variant, row["f_elec_hz"], c["conduction"],
                                  row["measured_iron_w"], 0.0, c, c["model_iron_w"]))
    return out


def materu_points(path: Path) -> list[Point]:
    out = []
    for row in json.loads(Path(path).read_text())["rows"]:
        for variant in ("nominal", "shifted"):
            c = row.get(variant)
            if c is not None:
                out.append(_point("materu", "materu", f"T{row['table']}.{row['index'] + 1}", variant, c["f_elec_hz"],
                                  c["conduction"], row["measured_iron_w"], c["stray_addback_w"], c, c["iron_w"]))
    return out


def urgera_points(path: Path) -> list[Point]:
    raise NotImplementedError("no Newcastle 12/8 record format exists (plan Task 4)")


def load_record() -> dict:
    return json.loads(RECORD.read_text())


def _curves(points: list[Point]) -> dict:
    return dict(single=curve(points, SINGLE, SINGLE_NODES), continuous=curve(points, CONTINUOUS, CONTINUOUS_NODES))


def per_machine_nodes(points: list[Point]) -> tuple[float, ...]:
    """Single-pulse nodes at each machine's measured frequencies: Materu's highest, then the distinct Kiyota ones
    (grouped at 1e-6 Hz, the highest of a group)."""
    sel = [p for p in points if p.conduction == SINGLE]
    nodes = {round(p.f_hz, 6): p.f_hz for p in sorted(sel, key=lambda p: p.f_hz) if p.family == "kiyota"}
    materu = [p.f_hz for p in sel if p.machine == "materu"]
    if not materu or not nodes:
        raise ValueError("per_machine needs single-pulse points from both Materu and Kiyota")
    return tuple(sorted({*nodes.values(), max(materu)}))


def _held_curve(points: list[Point], conduction: str, nodes: tuple[float, ...]):
    """Curve at `nodes` with the monotone hold: a node whose band is set by the same machine family as the previous
    node takes max(own, previous); returns the curve and the nodes the hold raised."""
    sel = [p for p in points if p.conduction == conduction]
    out, held, lo, prev = [], [], 0.0, None
    for f, (_, v) in zip(nodes, curve(points, conduction, nodes)):
        top = max((p for p in sel if lo < p.f_hz <= f), key=lambda p: p.ratio)
        if prev and prev[0] == top.family and prev[1] > v:
            held.append(dict(conduction=conduction, f_hz=f, own=v, held=prev[1], set_by=prev[2]))
            v = prev[1]
        else:
            prev = (top.family, v, f"{top.machine} {top.name} {top.variant}")
        out.append((f, v))
        lo = f
    return tuple(out), held


def per_machine_single(points: list[Point]) -> tuple[tuple[tuple[float, float], ...], list[dict]]:
    return _held_curve(points, SINGLE, per_machine_nodes(points))


def _per_machine(points: list[Point]) -> dict:
    single, held = per_machine_single(points)
    continuous, held_c = _held_curve(points, CONTINUOUS, CONTINUOUS_NODES)
    return dict(single=single, continuous=continuous, held=held + held_c)


def main(argv=None) -> dict:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--kiyota", nargs="+", required=True, type=Path)
    ap.add_argument("--materu", type=Path, required=True)
    ap.add_argument("--urgera", type=Path)
    ap.add_argument("--chosen", choices=("all_machines", "kiyota_only", "per_machine"), default="all_machines")
    ap.add_argument("--json", type=Path, required=True)
    a = ap.parse_args(argv)
    kiyota, dc = [], {}
    for path in a.kiyota:
        rec = json.loads(path.read_text())
        label = "kiyota_" + f"{1e3 * rec['stator_yoke']:.1f}".replace(".", "p")
        kiyota += kiyota_points(path, label)
        dc.update({f"{label}_{r['name']}": r["dc_copper_check"] for r in rec["points"] if r.get("dc_copper_check")})
    points = kiyota + materu_points(a.materu) + (urgera_points(a.urgera) if a.urgera else [])
    curves = dict(all_machines=_curves(points), kiyota_only=_curves(kiyota), per_machine=_per_machine(points))
    chosen = curves[a.chosen]
    bad = uncovered(points, chosen["single"], chosen["continuous"])
    version = re.search(r'__version__ = "([^"]+)"', (ROOT / "src/srmapp/__init__.py").read_text()).group(1)
    record = dict(rule=RULE_PER_MACHINE if a.chosen == "per_machine" else RULE, points=[asdict(p) for p in points], curves=curves, chosen=a.chosen,
                  uncovered=[asdict(p) for p in bad], ac_copper_band=list(AC_COPPER_BAND), stray=STRAY,
                  old_curves=OLD_CURVES, dc_copper_check=dc, srmapp_version=version)
    a.json.parent.mkdir(parents=True, exist_ok=True)
    a.json.write_text(json.dumps(record, indent=1))
    if bad:
        raise SystemExit(f"points above the chosen curves: {[(p.machine, p.name, p.variant, p.ratio) for p in bad]}")
    return record


if __name__ == "__main__":
    main(sys.argv[1:])
