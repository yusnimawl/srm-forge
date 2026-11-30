import importlib.util
import math
import time
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location("rating_memory_probe", Path(__file__).parents[2] / "examples" / "rating_memory_probe.py")
probe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe)


def test_memory_stat_parses_key_value_lines():
    assert probe.memory_stat("anon 1048576\nfile 2097152\n") == {"anon": 1048576, "file": 2097152}


def test_cgroup_dir_from_proc_line(tmp_path):
    assert probe.cgroup_dir("0::/user.slice/x.scope\n", tmp_path) == tmp_path / "user.slice/x.scope"
    assert probe.cgroup_dir("1:name=systemd:/x\n", tmp_path) is None     # no cgroup v2 line


def test_slope_in_mb_per_stroke():
    assert probe.slope_mb([{"stroke": 0, "rss_mb": 100.0}, {"stroke": 10, "rss_mb": 1110.0}]) == pytest.approx(101.0)
    assert math.isnan(probe.slope_mb([{"stroke": 0, "rss_mb": 100.0}]))


def test_sample_without_cgroup_files(tmp_path):
    s = probe.sample(3, time.monotonic(), tmp_path / "missing")
    assert s["stroke"] == 3 and s["rss_mb"] > 0 and s["hwm_mb"] >= s["rss_mb"]
    assert all(s[k] is None for k in ("cg_current_mb", "cg_swap_mb", "cg_peak_mb", "anon_mb", "file_mb"))
