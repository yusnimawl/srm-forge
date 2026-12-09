"""One Gmsh initialisation per process; a fresh, isolated model per use."""
import ctypes
import itertools
import signal
import threading
from collections.abc import Iterator
from contextlib import contextmanager

import gmsh

_initialized = False
_counter = itertools.count()
# gmsh keeps one global current model and is not thread-safe, so one thread at a time
# holds it (re-entrant, so a nested gmsh_model() in the same thread does not deadlock).
_lock = threading.RLock()


@contextmanager
def gmsh_model() -> Iterator[str]:
    global _initialized
    with _lock:
        if not _initialized:
            gmsh.initialize(readConfigFiles=False, interruptible=False)
            if hasattr(signal, "SIGPIPE") and signal.getsignal(signal.SIGPIPE) == signal.SIG_IGN:
                # gmsh resets SIGPIPE to default behind Python's back; a closed socket would then kill the process.
                libc = ctypes.CDLL(None)
                libc.signal.restype = ctypes.c_void_p
                libc.signal(signal.SIGPIPE, ctypes.c_void_p(1))
            gmsh.option.setNumber("General.Terminal", 0)
            _initialized = True
        name = f"srm_{next(_counter)}"
        gmsh.model.add(name)
        try:
            yield name
        finally:
            gmsh.model.setCurrent(name)
            gmsh.model.remove()
