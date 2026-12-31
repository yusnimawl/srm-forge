"""Verify public first-pulse data and summarize all resolutions without a solver."""

import csv

import numpy as np

from .run import BASE, HERE, STEP, guards, read, require, restore, sha


def main():
    dest = BASE / "m01-r14"
    receipt = read(dest / "receipt.json")
    require(receipt["plan"] == sha(HERE / "plan.json"), "registration")
    require(guards() == read(HERE / "plan.json"), "sources")
    model = restore()
    require(receipt["attempts"] == guards()["steps_ns"], "resolution")
    rows = []
    for ns in receipt["attempts"]:
        case = read(dest / f"result-{ns}.json")
        require(case["onset_ns"] == 75600 and case["ns"] == ns, "time")
        require([s["ns"] for s in case["samples"]] == [25000, 75000], "ADC")
        residual = (
            case["bus_j"]
            - sum(case[k + "_j"] for k in ("device", "heat", "converted", "stored"))
        ) / 45e-6
        require(
            abs(residual) <= 5 and abs(residual - case["balance_w"]) < 1e-8, "balance"
        )
        for state in case["states"]:
            x = np.array(state["amps"])
            h = model.curve(state["tick"] * STEP)
            np.testing.assert_allclose(h @ x, state["flux"], atol=1e-14)
            np.testing.assert_allclose(model.state(state["tick"], x)["nm"], state["nm"])
            require(
                state["gates"] == [0, 3, 3, 3] and x[0] == 0 and state["flux"][0] > 0,
                "open",
            )
        rows.append(
            [
                ns,
                case["onset_ns"],
                *case["peak_a"],
                *case["rms_a"],
                case["balance_w"],
                case["max_distance_a"],
            ]
        )
    with (dest / "pulse.csv").open("w", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(
            [
                "step_ns",
                "onset_ns",
                *[f"{s}_{p}_a" for s in ("peak", "rms") for p in "ABCD"],
                "balance_w",
                "max_distance_a",
            ]
        )
        writer.writerows(rows)
    print("Maximum spread by column", np.ptp(np.asarray(rows)[:, 2:], axis=0))


if __name__ == "__main__":
    main()
