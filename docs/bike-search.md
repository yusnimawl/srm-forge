# Bike search: run guide

`srmapp.bike_search` runs the bike search for several wheel-to-motor ratios, seeds and coolings, and writes one line per design. Spec files: `examples/bike_search_smoke.json` (part 5: 1 run key, 12 candidates) and `examples/bike_search.json` (part 6: 6 run keys). Both specs have one cooling (`jacket`) for now. A second cooling is one more entry in `coolings`, once the owner sets the end spray values.

## Run key

One run key is (ratio, cooling, seed). The ratio sets the top speed (wheel rpm x ratio), the base speed and the peak torque. The other requirements come from the spec. A run key gives one search.

## Output

`OUT_DIR/search.jsonl` holds one JSON line per evaluated design and one summary line per finished run key. The fields are in `design_line` and `summary_line` (`src/srmapp/bike_search.py`).

## Maps and cooling

Coolings share maps (the cooling changes only the rating). The ratios do not share maps. The coolings of one design set run back to back, so a second cooling reads the maps from the cache. The example specs have one cooling.

## Time

One rated design takes about an hour (the 8/6 screening rating took 3298 s). A run key rates up to 12 designs (part 6), so part 6 (6 run keys, ratios x 2 seeds) takes days. Part 5 runs 2 designs per run key.

## Before part 6

- Open: the iron-loss factor at high power, and the current-limit grid.

## Launch

From the repository root. The cache directory must be on /home, not under /tmp.

```bash
systemd-run --user --unit=bike-smoke --collect -p WorkingDirectory=$PWD -p KillMode=mixed \
  -p TimeoutStopSec=600 -p SuccessExitStatus=143 -p MemoryMax=24G -p OOMPolicy=continue --setenv=PYTHONPATH=src \
  .venv/bin/python -u -m srmapp.bike_search run examples/bike_search_smoke.json runs/bike-smoke --cache-dir cache-bike
journalctl --user -u bike-smoke -f           # watch
systemctl --user stop bike-smoke             # stop
.venv/bin/python -m srmapp.bike_search report runs/bike-smoke
```

A stop (exit 143) is a normal exit. `KillMode=mixed` sends SIGTERM to the main process only, so it cancels the pool itself. Part 6 is the same with `--unit=bike-search`, `examples/bike_search.json` and `runs/bike-search`.

## Resume

Run the same line again. Finished designs and run keys are skipped.

## Changed spec

A changed spec, or a new srmapp or srmcore version, needs a new output directory (the run hash changes). Do not commit `runs/` or the cache.
