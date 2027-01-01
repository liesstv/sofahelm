"""Room gamepads, fixed-state input and explicit Bluetooth pairing."""

import socket
import subprocess
import time
from gi.repository import Gio

scan = None
pairing = None
selected = {}
last_status = ""


def emit(slot, mask):
    if (
        type(slot) is not int
        or not 0 <= slot < 4
        or (mask is not None and (type(mask) is not int or not 0 <= mask <= 65535))
    ):
        return False
    data = bytes((slot, int(mask is not None))) + (mask or 0).to_bytes(2, "big")
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as s:
            s.settimeout(0.05)
            s.sendto(data, "/run/sofahelm-pads/input")
        return True
    except OSError:
        return False


def bluez():
    bus = Gio.bus_get_sync(Gio.BusType.SYSTEM)
    tree = bus.call_sync(
        "org.bluez",
        "/",
        "org.freedesktop.DBus.ObjectManager",
        "GetManagedObjects",
        None,
        None,
        0,
        1500,
        None,
    ).unpack()[0]
    devices = {}
    for interfaces in tree.values():
        d = interfaces.get("org.bluez.Device1", {})
        if (
            d.get("Icon") == "input-gaming"
            or d.get("Class", 0) & 0x1FFC in (0x504, 0x508)
            or d.get("Appearance") in (963, 964)
        ):
            devices[d["Address"]] = d
    return devices


def inventory(action, text):
    global scan, pairing, last_status
    from evdev import InputDevice, list_devices, ecodes as ec

    attached = []
    for path in list_devices():
        try:
            device = InputDevice(path)
            try:
                keys = device.capabilities().get(ec.EV_KEY, [])
                if ec.BTN_GAMEPAD in keys or ec.BTN_JOYSTICK in keys:
                    kind = (
                        "Phone"
                        if device.name.startswith("SofaHelm Gamepad")
                        else ("Bluetooth" if device.info.bustype == 5 else "USB")
                    )
                    attached.append(dict(name=device.name[:60], kind=kind))
            finally:
                device.close()
        except OSError:
            pass
    devices = bluez()

    def start(*args):
        return subprocess.Popen(
            ["bluetoothctl", "--timeout", "20", *args],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    if action == "ScanPads" and (not scan or scan.poll() is not None):
        scan = start("scan", "on")
        last_status = ""
    if pairing and pairing.poll() is not None:
        last_status = (
            "Pairing command finished. Check the connected list."
            if pairing.returncode == 0
            else "Could not connect. Put the controller in pairing mode and retry."
        )
        pairing = None
    if action == "PairPad":
        if pairing or text not in devices or selected.get(text, 0) < time.monotonic():
            return False
        pairing = start("connect" if devices[text].get("Paired") else "pair", text)
        last_status = "Connecting…"
    available = []
    for addr, d in devices.items():
        if d.get("Connected"):
            continue
        if not d.get("Paired") and "RSSI" not in d:
            continue
        selected[addr] = time.monotonic() + 30
        available.append(
            dict(
                name=d.get("Alias", "Controller")[:54],
                key=addr,
                paired=bool(d.get("Paired")),
            )
        )
    return dict(
        attached=attached,
        available=available[:12],
        status=last_status,
        busy=bool((scan and scan.poll() is None) or pairing),
    )
