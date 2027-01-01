"""Room-local playback history. Never accept a URL from the remote."""

import json
from pathlib import Path
import re
import secrets
import subprocess
from urllib.parse import urlsplit

from gi.repository import Atspi, Gio, GLib

path = Path.home() / ".local/state/sofahelm/recent.json"
try:
    items = json.loads(path.read_text())
except (OSError, ValueError):
    items = []


def remember(app, title, route=""):
    title = " ".join(title.split())[:150]
    if not title:
        return
    previous = next(
        (
            i
            for i in items
            if i["app"] == app
            and (i["route"] == route if route else i["title"] == title)
        ),
        None,
    )
    if previous:
        items.remove(previous)
    items.insert(
        0,
        dict(
            app=app,
            title=title,
            route=route,
            id=previous["id"] if previous else secrets.token_hex(12),
        ),
    )
    del items[30:]
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(items))
    tmp.chmod(0o600)
    tmp.replace(path)


def listing():
    return {"items": [{k: i[k] for k in ("app", "title", "id")} for i in items]}


def route_for(app, origin, uri):
    url = urlsplit(uri)
    if urlsplit(origin)[:2] != url[:2] or url.scheme != "https":
        return ""
    patterns = {
        "Prime": r"/(?:region/[a-z]{2}/)?detail/[a-zA-Z0-9]+/?",
        "Nebula": r"/videos/[\w-]+",
        "Lingopie": r"/app/show/\d+/episode/\d+",
        "Netflix": r"/watch/\d+",
        "Viki": r"/(?:[a-z]{2}/)?videos/[\w-]+",
        "Watch": r"/[\w./~-]+",
    }
    if app == "Watch" and url.path == "/watch":
        from urllib.parse import parse_qs

        video = parse_qs(url.query).get("v", [""])[0]
        if re.fullmatch(r"[\w-]+", video):
            return "/watch?v=" + video
    if re.fullmatch(patterns.get(app, r"(?!)"), url.path) and not url.path.startswith(
        "//"
    ):
        return url.path
    return ""


def playing(app, origin, browser=None):
    bus = Gio.bus_get_sync(Gio.BusType.SESSION)

    def call(name, path, interface, method, args=None):
        return bus.call_sync(
            name, path, interface, method, args, None, Gio.DBusCallFlags.NONE, 500, None
        ).unpack()[0]

    for name in call(
        "org.freedesktop.DBus",
        "/org/freedesktop/DBus",
        "org.freedesktop.DBus",
        "ListNames",
    ):
        if not name.startswith("org.mpris.MediaPlayer2."):
            continue
        props = call(
            name,
            "/org/mpris/MediaPlayer2",
            "org.freedesktop.DBus.Properties",
            "GetAll",
            GLib.Variant("(s)", ("org.mpris.MediaPlayer2.Player",)),
        )
        if props.get("PlaybackStatus") != "Playing":
            continue
        meta = props.get("Metadata", {})
        route = route_for(app, origin, meta.get("xesam:url", ""))
        title = meta.get("xesam:title")
        if not route and title and browser and app in ("Nebula","Prime","Watch","Lingopie"):
            # Chromium sometimes omits the page URL in its media metadata.
            pid=call("org.freedesktop.DBus","/org/freedesktop/DBus","org.freedesktop.DBus",
                     "GetConnectionUnixProcessID",GLib.Variant("(s)",(name,)))
            window=browser()
            if not window or window.get_process_id()!=pid:
                continue
            for node in descendants(window,[240]):
                if node.get_role_name()=="document web" and node.get_state_set().contains(Atspi.StateType.SHOWING):
                    attrs=node.get_document_attributes()
                    route=route_for(app,origin,attrs.get("DocURL") or attrs.get("URI",""))
                    if route:break
        if route and title:
            return title, route


def descendants(node, budget):
    if not node or budget[0] <= 0:
        return
    budget[0] -= 1
    yield node
    for child in node:
        if budget[0] <= 0:
            break
        yield from descendants(child, budget)


def jelly_cards(window, origin, search=False):
    """Read only the visible Jellyfin document and the requested shelf."""
    if not window:
        return []
    for doc in descendants(window, [250]):
        if doc.get_role_name() != "document web" or not doc.get_state_set().contains(
            Atspi.StateType.SHOWING
        ):
            continue
        attrs = doc.get_document_attributes()
        uri = attrs.get("DocURL") or attrs.get("URI", "")
        if urlsplit(uri)[:2] != urlsplit(origin)[:2]:
            continue
        cards = []
        active = False
        for node in descendants(doc, [1000]):
            role = node.get_role_name()
            if search and role == "entry":
                active = True
            if role == "heading" and not search:
                if active:
                    break
                active = "continue watching" in (node.get_name() or "").lower()
            if not active:
                continue
            if (
                role == "button"
                and (node.get_name() or "").lower() == "play"
                and "cardOverlayButton" in node.get_attributes().get("class", "")
            ):
                if len(cards) >= 12:
                    break
                cards.append([[], node, None])
            if (
                cards
                and role == "link"
                and "textActionButton" in node.get_attributes().get("class", "")
            ):
                name = (node.get_name() or "").strip()
                if name and len(cards[-1][0]) < 2:
                    cards[-1][0].append(name)
                    cards[-1][2] = node
        return [
            (" · ".join(names)[:150], play, link)
            for names, play, link in cards
            if names
        ]
    return []


def dismiss_viki_notice(window):
    if not window:
        return False
    for doc in descendants(window, [260]):
        if doc.get_role_name() != "document web" or not doc.get_state_set().contains(
            Atspi.StateType.SHOWING
        ):
            continue
        attrs = doc.get_document_attributes()
        uri = urlsplit(attrs.get("DocURL") or attrs.get("URI", ""))
        if (
            uri.scheme != "https"
            or uri.hostname != "www.viki.com"
            or "/videos/" not in uri.path
        ):
            continue
        for bar in descendants(doc, [180]):
            if bar.get_role_name() != "status bar" or bar.get_child_count() > 6:
                continue
            children = list(descendants(bar, [15]))
            match = any(
                n.get_role_name() == "paragraph"
                and "Text" in n.get_interfaces()
                and Atspi.Text.get_text(n, 0, -1).startswith(
                    "Content protection is limiting video quality."
                )
                for n in children
            )
            if match:
                for button in children:
                    if (
                        button.get_role_name() == "button"
                        and button.get_name() == "Close"
                        and button.get_state_set().contains(Atspi.StateType.SHOWING)
                    ):
                        return button.do_action(0)
    return False


def timeline(app, origin, action, text=""):
    """Use the managed browser's own MPRIS clock, in microseconds."""
    import hashlib

    if app not in ("Netflix", "Viki", "Jellyfin", "Watch", "Lingopie", "Nebula", "Prime"):
        return False
    bus = Gio.bus_get_sync(Gio.BusType.SESSION)
    db = "org.freedesktop.DBus"
    player = "org.mpris.MediaPlayer2.Player"

    def call(name, interface, method, args=None):
        path = "/org/freedesktop/DBus" if interface == db else "/org/mpris/MediaPlayer2"
        return bus.call_sync(
            name,
            path,
            interface,
            method,
            args,
            None,
            Gio.DBusCallFlags.NONE,
            1200,
            None,
        ).unpack()

    main_pid = subprocess.run(
        ["systemctl","--user","show","--value","-p","MainPID","sofahelm-player.service"],
        capture_output=True,text=True,timeout=2).stdout.strip()
    for name in call(db, db, "ListNames")[0]:
        if not name.startswith("org.mpris.MediaPlayer2."):
            continue
        pid = call(db, db, "GetConnectionUnixProcessID", GLib.Variant("(s)", (name,)))[
            0
        ]
        if (
            str(pid) != main_pid and not Path(f"/proc/{pid}/cgroup")
            .read_text()
            .strip()
            .endswith("/sofahelm-player.service")
        ):
            continue
        props = call(
            name,
            "org.freedesktop.DBus.Properties",
            "GetAll",
            GLib.Variant("(s)", (player,)),
        )[0]
        meta = props.get("Metadata", {})
        if props.get("PlaybackStatus") not in ("Playing", "Paused"):
            continue
        track = meta.get("mpris:trackid", "")
        url = meta.get("xesam:url", "")
        if url.startswith("http") and urlsplit(url)[:2] != urlsplit(origin)[:2]:
            continue
        duration = meta.get("mpris:length", 0)
        position = props.get("Position", 0)
        stamp = hashlib.sha256(
            json.dumps([name, track, url, meta.get("xesam:title")]).encode()
        ).hexdigest()[:24]
        if action == "HoldPlayback":
            if props.get("PlaybackStatus") == "Playing" and props.get("CanPause"):
                call(name,player,"Pause")
                return stamp
            return False
        if action == "ResumePlayback":
            if props.get("PlaybackStatus")=="Paused" and text==stamp:
                call(name,player,"Play")
                return True
            return False
        if not props.get("CanSeek"):
            continue
        if action == "Timeline":
            if duration <= 0 or not track.startswith("/"):
                return False
            return dict(
                stamp=stamp,
                duration=duration // 1000000,
                position=max(0, position // 1000000),
            )
        if action == "SeekTo":
            code, _, value = text.partition(":")
            if (
                code != stamp
                or not value.isdecimal()
                or not track.startswith("/")
                or duration <= 0
            ):
                return False
            target = min(int(value) * 1000000, duration)
            call(name, player, "SetPosition", GLib.Variant("(ox)", (track, target)))
        elif action in ("SeekBack", "SeekForward"):
            delta = -10000000 if action == "SeekBack" else 10000000
            if duration <= 0 or not track.startswith("/") or "Position" not in props:
                return False
            target = max(0, min(duration, position + delta))
            call(name, player, "SetPosition", GLib.Variant("(ox)", (track, target)))
        else:
            return False
        return True
    return False
