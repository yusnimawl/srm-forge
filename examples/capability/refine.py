"""Tighten the leading light motor's shift/crossing estimates. Keep the common screen intact."""

from .analysis import csvfile, flatten, metrics, sensitivity
from .gears import Road, optimize
from .models import BUSES, OUT, digest, load_models, monitor, read, save
from .screen import omega, path, point, tables


def run():
    m = next(x for x in read(OUT / "motors.json") if x.get("id") == "H-7.0")
    model = load_models()["H"]
    grid = (360, 52)
    fractions = [1, 0.95, 0.9, 0.8]
    pre = tables(model, m, grid, fractions)
    cancel = monitor()
    curves = []
    details = []
    for bus in BUSES:
        # Check shift pairs, 10 km/h, and the knee with extra resolution.
        rpms = {r["rpm"] for r in read(path(m, bus))}
        rpms.update(
            [
                10166,
                9724,
                1944.8,
                13403.21,
                19836.96,
                12509.66,
                18935.28,
                13300,
                13600,
                13850,
                14100,
                14200,
                14300,
                14400,
                14600,
                14700,
                14800,
                14900,
                12880.8,
                19925.36,
                12600,
                12800,
                12900,
                13100,
                13500,
                13800,
                14000,
                14250,
                14500,
                15500,
                16500,
                17500,
                18900,
                19500,
                2033.2,
            ]
        )
        rows = []
        for rpm in sorted(rpms):
            stamp = digest(["refine1", m, grid, fractions, bus, rpm])
            p = OUT / "refined" / f"{stamp}.json"
            if not p.exists():
                if cancel():
                    raise RuntimeError("paused")
                save(p, point(model, m, bus, rpm, pre))
            row = read(p)
            rows.append(row)
            if "error" in row:
                continue
            opt = {}
            for j in range(len(fractions)):
                candidates = [r for r in row["controls"] if r["table"] == j and not r.get("rejected")]
                if candidates:
                    best = max(candidates, key=lambda c: c["em_nm"])
                    opt[f"cap_{fractions[j] * 100:.0f}_em_w"] = omega(rpm) * best["em_nm"]
                    opt[f"cap_{fractions[j] * 100:.0f}_pulse_w"] = omega(rpm) * (best["single_nm"] or 0)
            details.append(
                dict(
                    id=m["id"],
                    bus=bus,
                    rpm=rpm,
                    shaft_w=row["shaft_w"],
                    shaft_nm=row["shaft_nm"],
                    peak_a=row["peak"],
                    device_a=row["device"],
                    j=row["j"],
                    cap_fraction=row["cap_fraction"],
                    rail_fraction=row["rail_fraction"],
                    **opt,
                )
            )
        curves.append(rows)
        print(bus, len(rows), metrics(rows), flush=True)
    csvfile("refined", details)
    save(OUT / "fine-curves.json", curves)
    # Compare the same motor under a discretionary 5% speed reserve, and 5%/10% shaft shortfalls.
    scenarios = []
    for label, rpm, share in [
        ("refined", 20000, 1.0),
        ("reserve", 19000, 1.0),
        ("P-5%", 20000, 0.95),
        ("P-10%", 20000, 0.90),
    ]:
        data = [
            [dict(r, shaft_nm=r["shaft_nm"] * share) if "shaft_nm" in r else r for r in curve]
            for curve in curves
        ]
        result = optimize(m, Road(ceiling=rpm), data)
        scenarios.extend(dict(r, label=label) for r in result)
    save(OUT / "fine-gears.json", scenarios)
    csvfile("scenario", flatten(scenarios))
    exact = [r for r in scenarios if r["label"] == "refined"]
    csvfile("fine-sensitivity", flatten(sensitivity(m, dict(zip(BUSES, curves, strict=True)), exact)))


if __name__ == "__main__":
    run()
