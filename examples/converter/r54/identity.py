"""Linux HIL identity and passive telemetry. HELLO is the only permitted request."""

import json
import subprocess
from contextlib import ExitStack
from dataclasses import asdict

from srmsil.hil.proto import Type
from srmsil.hil.session import HilSession
from srmsil.hil.transport import SerialTransport, discover


class IdentityOnly(SerialTransport):
    def send(self, type, payload=b""):
        if type != Type.HELLO or payload:
            raise ValueError("identity only")
        return super().send(type, payload)


def probe():
    from serial.tools.list_ports import comports

    ports = discover()
    names = (ports.teensy, ports.stlink)
    ids = [(p.vid, p.pid) for p in comports() if p.vid in (0x16C0, 0x0483)]
    if None in names or sorted(ids) != [(0x0483, 0x374E), (0x16C0, 0x0483)]:
        raise ValueError("expected one Teensy Serial and one ST-LINK V3")
    if subprocess.run(["fuser", *names], check=False).returncode != 1:
        raise ValueError("port ownership")
    with ExitStack() as stack:
        links = []
        for port in names:
            link = IdentityOnly(port)
            stack.callback(link.close)
            links.append(link)
        session = HilSession(*links)
        info = session.connect()
        session.wait(2)
        return {
            "rig": asdict(info),
            "live_frames": [len(session.emu_windows), len(session.ctrl_windows)],
            "bad_frames": [x.bad_frames for x in links],
            "errors": session.errors,
            "controller": [asdict(x) for x in session.ctrl_windows[-1:]],
            "emulator": [asdict(x) for x in session.emu_windows[-1:]],
        }


if __name__ == "__main__":
    print(json.dumps(probe(), indent=2, default=lambda m: m.model_dump()))
