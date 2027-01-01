"""Acknowledge only the version announcement on the configured Photos site."""
import json
import pathlib
import subprocess
import time
from urllib.parse import urlsplit

import gi
gi.require_version("Atspi", "2.0")
from gi.repository import Atspi, GLib


def announcement(dialog):
    if dialog.get_role_name() != "dialog" or dialog.get_child_count() > 20:
        return None
    children = list(dialog)
    heading = any((leaf.get_name() or "").strip().casefold() in
                  ("🎉 new version available", "new version available")
                  for item in children if item.get_role_name() == "paragraph"
                  for leaf in item)
    notes = any(item.get_role_name() == "link" and
                (item.get_name() or "").casefold() == "release notes" for item in children)
    if not heading or not notes:
        return None
    return next((item for item in children if item.get_role_name() == "button"
                 and (item.get_name() or "").casefold() == "acknowledge"
                 and item.get_state_set().contains(Atspi.StateType.SHOWING)), None)


def find_notice(node, origin, depth=0):
    if not node or depth > 15:
        return None
    if node.get_role_name() == "document web":
        uri = node.get_document_attributes().get("URI", "")
        if urlsplit(uri)[:2] != origin or not node.get_state_set().contains(Atspi.StateType.SHOWING):
            return None
        for body in node:
            if body.get_attributes().get("tag") != "body":
                continue
            for dialog in body:
                button = announcement(dialog)
                if button:
                    return button
        return None
    for child in node:
        button = find_notice(child, origin, depth + 1)
        if button:
            return button
    return None


def check(pid, origin):
    for app in Atspi.get_desktop(0):
        if app.get_process_id() != pid:
            continue
        for frame in app:
            if not frame.get_state_set().contains(Atspi.StateType.ACTIVE):
                continue
            button = find_notice(frame, origin)
            if button:
                return button.do_action(0)
    return False


if __name__ == "__main__":
    origin = urlsplit(json.loads(pathlib.Path("/etc/sofahelm-sites.json").read_text())["Photos"])[:2]
    if origin[0] != "https" or not origin[1]:
        raise SystemExit(1)
    Atspi.init()
    pid = int(subprocess.check_output(["systemctl", "--user", "show", "--value",
                                      "-p", "MainPID", "sofahelm-player.service"]))
    for attempt in range(120):
        if not pid or not pathlib.Path(f"/proc/{pid}").exists():
            break
        try:
            if check(pid, origin):
                print("Immich version notice acknowledged", flush=True)
                break
        except GLib.Error:
            pass
        time.sleep(2 if attempt < 30 else 5)
