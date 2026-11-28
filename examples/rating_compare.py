"""Compare two rating_timing.py records: python examples/rating_compare.py A.json B.json

Prints the largest relative difference per quantity; exits 1 above TOL or when the stroke counts differ."""
import json
import sys

TOL = 1e-6


def rel(a, b):
    return abs(a - b) / max(abs(a), abs(b), 1e-300) if a != b else 0.0


def compare(a: dict, b: dict) -> tuple[dict[str, float], bool]:
    ok = len(a["strokes"]) == len(b["strokes"]) and len(a["speeds"]) == len(b["speeds"])
    worst: dict[str, float] = {}
    if ok:
        for key, rows_a, rows_b in (("speeds", a["speeds"], b["speeds"]), ("strokes", a["strokes"], b["strokes"])):
            names = ("continuous_nm", "peak_nm") if key == "speeds" else ("ask_nm", "torque_avg_nm", "iron_w")
            for name in names:
                worst[name] = max(rel(x[name], y[name]) for x, y in zip(rows_a, rows_b))
    return worst, ok and all(v <= TOL for v in worst.values())


if __name__ == "__main__":
    a, b = (json.load(open(p)) for p in sys.argv[1:3])
    worst, ok = compare(a, b)
    print(f"strokes {len(a['strokes'])} vs {len(b['strokes'])}; rating_s {a.get('rating_s')} vs {b.get('rating_s')}")
    for name, v in worst.items():
        print(f"{name}: {v:.3e}")
    print("PASS" if ok else "FAIL")
    sys.exit(0 if ok else 1)
