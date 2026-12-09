import subprocess
import sys

import pytest

CHILD = """
import threading
from srmcore.geometry.session import gmsh_model

def ignored():
    for line in open("/proc/self/status"):
        if line.startswith("SigIgn:"):
            return bool(int(line.split()[1], 16) >> 12 & 1)

def work():
    with gmsh_model():
        pass

t = threading.Thread(target=work)
t.start()
t.join()
assert ignored(), "SIGPIPE reset to default by gmsh"
"""


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="reads /proc")
def test_sigpipe_stays_ignored_after_gmsh_init_in_thread():
    r = subprocess.run([sys.executable, "-c", CHILD], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
