"""Recheck the zero-offset archive and export compact evidence. No solve path."""

import itertools
import os
from pathlib import Path

import numpy as np

from ..r5.field import score
from ..r48.plan import (
    BASE,
    ENDS,
    OUT,
    PITCH,
    PLAN,
    PRIOR,
    START,
    digest,
    read,
    require,
    sha,
)
from ..r49.report import evaluate, result, save, stream
from .iron import DEST


def attempts():
    hold = read(Path(os.environ["HOLD"]))
    for seq, cost, status in hold["zero_cost"]:
        a = read(OUT / f"attempt-{seq:03}/receipt.json")
        wall, peak = (OUT / f"wall-{seq:03}").read_text().splitlines()[-1].split()
        permit = a["permit"]
        require(
            seq == permit["sequence"]
            and status == a["stop"]
            and float(wall) == cost <= permit["seconds"],
            "receipt",
        )
        yield {
            "sequence": seq,
            "status": status,
            "wall_s": cost,
            "peak_kib": peak,
            "commit": permit["commit"],
            "plan": permit["plan"],
            "through": permit["through"],
            "cap_s": permit["seconds"],
            "base_s": a["base_s"],
        }


def checked(f):
    x = read(f)
    require(
        digest(x["data"]) == x["digest"]
        and x["id"] == read(f.with_suffix(".spent"))["id"],
        "reservation",
    )
    return x


def blocks():
    prev = {n: digest(read(BASE / f"m01-r40/result-{n}.json")) for n in [100, 50]}
    codes = []
    for i, end in enumerate(ENDS):
        folder = OUT / f"block-{i:02}"
        c = read(folder / "complete.json")
        start = ENDS[i - 1] if i else START
        require(c["index"] == i and c["start"] == start and c["stop"] == end, "block")
        cells = [checked(f.with_suffix(".json")) for f in sorted(folder.glob("n*.npz"))]
        cold = len(list(folder.glob("n*-cold.json")))
        require(cold == len(list(folder.glob("n*-error.json"))), "cold")
        probes = read(folder / "frozen.json")
        require(len(probes) == (len(cells) if i else 152), "count")
        row = {
            "block": i,
            "start_ns": start,
            "end_ns": end,
            "placed": len(cells),
            "cold": cold,
            "placement_s": sum(x["elapsed_s"] for x in cells),
            "repairs": c.get("repairs", 0),
            "rejected_ns": "",
            "rejected_a": "",
            "mid_s": 0.0,
            "freeze": sha(folder / "frozen.json"),
            "second_freeze": "",
        }
        errors = []
        seconds = 0
        active = folder
        for j in range(row["repairs"] + 1):
            if j:
                rej = read(folder / "rejected-clock-100.json")
                active = folder / f"refine-{j:02}"
                row.update(
                    rejected_ns=rej["ns"],
                    rejected_a=rej["distance_a"],
                    mid_s=checked(active / "mid-0.json")["elapsed_s"],
                    second_freeze=sha(active / "frozen.json"),
                )
                require(
                    rej["distance_a"] > PLAN["radius_a"]
                    and len(read(active / "frozen.json")) == 2,
                    "repair",
                )
            for q in read(active / "frozen.json"):
                x = checked(active / (q["label"] + ".json"))
                r = x["data"]
                require(
                    x["id"] == digest(q) and digest(q["prediction"]) == q["sha256"],
                    "prediction",
                )
                comp = score(
                    {**PLAN, "mesh": [1248, 94231, 188247, 2496]}, q, r, r["mesh"]
                )
                require(
                    comp["verdict"] == "pass"
                    and digest(comp)
                    == digest(read(active / (q["label"] + "-check.json"))),
                    "probe",
                )
                errors.append(comp["checks"])
                seconds += x["elapsed_s"]
        row.update(probes=len(errors), validation_s=seconds)
        for k in errors[0]:
            row[k] = (min if k.startswith("min") else max)(x[k] for x in errors)
        for step, prior in prev.items():
            af, r, elapsed = result(folder, step)
            name = "result-50-resumed" if i == 2 and step == 50 else f"result-{step}"
            record = checked(af / (name + ".json"))
            require(
                af == active
                and record["id"]
                == digest(
                    {
                        "previous": prior,
                        "grid": step,
                        "frozen": sha(af / "frozen.json"),
                    }
                ),
                "chain",
            )
            prev[step] = record["digest"]
            row.update(
                {
                    f"replay_{step}_s": elapsed,
                    f"distance_{step}_a": r["max_distance_a"],
                    f"worst_{step}_ns": r["furthest_ns"],
                    f"delay_{step}_ns": max(map(abs, r["errors_ns"])),
                    f"trace_{step}": r["basis_sha"],
                    f"record_{step}": prev[step],
                }
            )
            if step == 50:
                for s in r["samples"]:
                    codes.append(
                        dict(
                            ns=s["ns"],
                            **{
                                k + "_" + letter: v
                                for k in ("adc", "amps", "request", "duty")
                                for letter, v in zip("ABCD", s[k], strict=True)
                            },
                        )
                    )
        yield row
    save(DEST / "feedback.csv", codes)


def waveform():
    """Downsample only for illustration. Integrate signed bridge current before decimation."""
    edges = np.arange(4, 69) * PITCH
    integrals = np.zeros((64, 4))
    rows = []
    peaks = {}
    for t in stream(50, START, ENDS[-1]):
        ns = t["ns"]
        sign = np.where(t["gates"] == 3, 1, np.where(t["gates"] == 0, -1, 0))
        left = (t["prior_amps"] * sign).sum(axis=1)
        right = (t["amps"] * sign).sum(axis=1)
        for k, (a, b) in enumerate(itertools.pairwise(edges)):
            j = (ns > a) & (ns - 50 < b)
            if not j.any():
                continue
            low = np.maximum(ns[j] - 50, a)
            high = np.minimum(ns[j], b)
            slope = (right[j] - left[j]) / 50
            u = right[j] + (low - ns[j]) * slope
            v = right[j] + (high - ns[j]) * slope
            w = (high - low) / PITCH
            x = t["prior_nm"][j]
            y = t["nm"][j]
            avg = y + ((low + high) / 2 - ns[j]) * (y - x) / 50
            integrals[k] += (
                w.sum(),
                w @ ((u + v) / 2),
                w @ ((u * u + u * v + v * v) / 3),
                w @ avg,
            )
        for window, a, b in [(1, edges[0], edges[32]), (2, edges[32], edges[-1])]:
            sub = (ns > a) & (ns - 50 < b)
            if not sub.any():
                continue
            g = t["gates"][sub]
            for bound in (np.maximum(ns[sub] - 50, a), np.minimum(ns[sub], b)):
                amps = t["amps"][sub]
                amps = amps + (bound - ns[sub])[:, None] / 50 * (
                    amps - t["prior_amps"][sub]
                )
                for dev, mask in [
                    ("U", g == 3),
                    ("L", g != 0),
                    ("D1", g != 3),
                    ("D2", g == 0),
                ]:
                    on = amps * mask
                    for ph, j in enumerate(on.argmax(axis=0)):
                        key = window, dev, "ABCD"[ph]
                        if key not in peaks or peaks[key]["peak_a"] < on[j, ph]:
                            peaks[key] = {
                                "window": window,
                                "device": dev,
                                "phase": "ABCD"[ph],
                                "peak_a": on[j, ph],
                                "ns": bound[j],
                            }
        for j in np.flatnonzero(ns % 5000 == 0):
            rows.append(
                dict(
                    ns=ns[j],
                    **dict(zip("ABCD", t["amps"][j], strict=True)),
                    nm=t["nm"][j],
                    link_a=right[j],
                )
            )
    require(np.allclose(integrals[:, 0], 1, rtol=0, atol=1e-10), "pitch coverage")
    save(DEST / "peaks.csv", list(peaks.values()))
    save(DEST / "waveform.csv", rows)
    save(
        DEST / "pitches.csv",
        [
            {
                "pitch": k + 4,
                "carrier_bin": int((edges[k] % 50000) // 2500),
                "link_a": a,
                "link_square_a2": b,
                "mean_nm": t,
                "converted_w": t * 18961.8 * np.pi / 30,
            }
            for k, (_, a, b, t) in enumerate(integrals)
        ],
    )


if __name__ == "__main__":
    charges = list(attempts())
    require(PRIOR + sum(x["wall_s"] for x in charges) < 180000, "wall")
    save(DEST / "attempts.csv", charges)
    save(DEST / "blocks.csv", list(blocks()))
    waveform()
    from ..r48.plan import persist
    from ..r48.windows import measure

    # Match available spans at different carrier phase separations. Diagnostic only.
    lags = {}
    for lag in [0, 32, 33, 42]:
        start = (4 + lag) * PITCH
        end = start + 22 * PITCH
        v = measure(stream(50, start, end), start, end)
        require(all(v["checks"].values()), "lag span")
        lags[str(lag)] = {k: v[k] for k in ("phase", "devices", "powers_w")}
    persist(DEST / "lags.json", lags)
    for n in range(2):
        v = evaluate(n, OUT.parent / "m01-r50")
        require(
            digest(v) == digest(read(BASE / f"m01-r{49 + n}/window-{n + 1}.json")),
            "window",
        )
