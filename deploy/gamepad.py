"""Expose only four fixed gamepad layouts on a local socket, never raw input events."""

import os
import pwd
import socket
import time
from evdev import AbsInfo, UInput, ecodes as ec

keys = [
    ec.BTN_SOUTH,
    ec.BTN_EAST,
    ec.BTN_WEST,
    ec.BTN_NORTH,
    ec.BTN_TL,
    ec.BTN_TR,
    ec.BTN_SELECT,
    ec.BTN_START,
    ec.BTN_THUMBL,
    ec.BTN_THUMBR,
]
axes = [
    ec.ABS_HAT0X,
    ec.ABS_HAT0Y,
    ec.ABS_X,
    ec.ABS_Y,
    ec.ABS_RX,
    ec.ABS_RY,
    ec.ABS_Z,
    ec.ABS_RZ,
]


class OutputOnlyPad(UInput):
    def _find_device(self, fd):
        # The service may write /dev/uinput but cannot read event devices.
        # Skip evdev's retry loop for an input handle we never use.
        return None


def device(slot):
    def axis(code):
        lo, hi = (
            (-1, 1)
            if code in axes[:2]
            else ((0, 255) if code in axes[6:] else (-32768, 32767))
        )
        return code, AbsInfo(0, lo, hi, 0, 0, 0)

    return OutputOnlyPad(
        {ec.EV_KEY: keys, ec.EV_ABS: [axis(code) for code in axes]},
        name=f"SofaHelm Gamepad {slot + 1}",
        vendor=0x045E,
        product=0x028E,
        version=0x0114,
        phys=f"sofahelm/input{slot}",
    )


def emit(pad, mask):
    for i, key in enumerate(keys):
        pad.write(ec.EV_KEY, key, (mask >> i) & 1)
    x, y = (
        ((mask >> 11) & 1) - ((mask >> 10) & 1),
        ((mask >> 13) & 1) - ((mask >> 12) & 1),
    )
    for code, value in zip(
        axes,
        (
            x,
            y,
            x * 32767,
            y * 32767,
            0,
            0,
            255 * ((mask >> 14) & 1),
            255 * ((mask >> 15) & 1),
        ),
    ):
        pad.write(ec.EV_ABS, code, value)
    pad.syn()


def main():
    path = "/run/sofahelm-pads/input"
    if os.path.exists(path):
        os.unlink(path)
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    sock.bind(path)
    os.chown(path, 0, pwd.getpwnam("sofahelm").pw_gid)
    os.chmod(path, 0o660)
    sock.settimeout(0.1)
    pads = {}
    while True:
        try:
            data = sock.recv(5)
        except socket.timeout:
            data = b""
        now = time.monotonic()
        if len(data) == 4 and data[0] < 4 and data[1] in (0, 1):
            slot = data[0]
            if data[1] == 0:
                if slot in pads:
                    pads.pop(slot)[0].close()
            else:
                mask = int.from_bytes(data[2:], "big")
                pad = pads[slot][0] if slot in pads else device(slot)
                emit(pad, mask)
                pads[slot] = (pad, now, mask)
        for slot, (pad, t, mask) in list(pads.items()):
            if now - t > 5:
                pad.close()
                del pads[slot]
            elif now - t > 0.8 and mask:
                emit(pad, 0)
                pads[slot] = (pad, t, 0)


if __name__ == "__main__":
    main()
