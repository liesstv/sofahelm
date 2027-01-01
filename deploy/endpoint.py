#!/usr/bin/python3
"""GNOME pilot. Remote access is restricted to an authenticated SSH tunnel."""
import asyncio
import json
from urllib.parse import urlencode, quote
import aiohttp
import hmac
import os
import pathlib
import pwd
import secrets
import shutil
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

if pwd.getpwuid(os.getuid()).pw_name != "sofahelm":
    raise SystemExit

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Atspi", "2.0")
from gi.repository import Atspi, Gtk, GLib, Gdk, GdkPixbuf, Gio

from frame import Frame

runtime = pathlib.Path(os.environ["XDG_RUNTIME_DIR"])
token = secrets.token_urlsafe(32)
actions = ["Netflix", "Viki", "Home", "Mute", "VolumeDown", "VolumeUp"]
config = pathlib.Path("/etc/sofahelm-sites.json")
sites = json.loads(config.read_text()) if config.exists() else {}
if sites:
    assert all(url.startswith("https://") for url in sites.values())
    actions[2:2] = ["Jellyfin", "Photos"]
if "Watch" in sites:
    actions.insert(4, "Watch")
columns = 3 if len(actions) == 9 else 2
player = False
port = 18746


KEYS = {
    "Up": (0xff52,), "Down": (0xff54,), "Left": (0xff51,), "Right": (0xff53,),
    "Select": (0xff0d,), "Next": (0xff09,), "Previous": (0xffe1, 0xff09),
    "Backspace": (0xff08,),
    "Back": (0xffe9, 0xff51), "PlayPause": (0x20,), "Escape": (0xff1b,),
}


buttons = []
profile_mode = False


def stop_player():
    global player
    if player:
        subprocess.run(["systemctl", "--user", "stop", "sofahelm-player.service"],
                       timeout=10, stderr=subprocess.DEVNULL)
        player = False


def watch_target(cards, key, height):
    """Use row tops so captions of different heights cannot change columns."""
    current = next((c for c in cards if c[3]), None)
    if current is None:
        visible = [c for c in cards if 0 <= c[2] < height]
        return min(visible, key=lambda c: (c[2], c[1]), default=None)
    _, x, y, _, _ = current
    sign = 1 if key in ("Right", "Down") else -1
    if key in ("Left", "Right"):
        peers = [c for c in cards if abs(c[2]-y) < 30 and sign*(c[1]-x) > 5]
        return min(peers, key=lambda c: abs(c[1]-x), default=current)
    peers = [c for c in cards if sign*(c[2]-y) > 30]
    if not peers:
        return None if key == "Up" else current
    top = min(peers, key=lambda c: abs(c[2]-y))[2]
    return min((c for c in peers if abs(c[2]-top) < 30), key=lambda c: abs(c[1]-x))


def navigate(frame, key):
    """Choose a visible target in the requested direction within the active page."""
    if key not in ("Left", "Right", "Up", "Down"):
        return False
    state = Atspi.StateType
    targets = []
    scanned = 0
    tiles = []
    cards = []
    header_links = []
    limit = 5000 if watch else 620

    def walk(node, page=False, row=False):
        nonlocal scanned
        if node is None or scanned >= limit:
            return
        scanned += 1
        role = node.get_role_name()
        if role == "document web":
            if not node.get_state_set().contains(state.SHOWING):
                return
            page = True
        if page and role == "landmark" and "carousel-row" in node.get_attributes().get("class", "").split():
            box = node.get_extents(Atspi.CoordType.WINDOW)
            if box.y < -box.height - 250 or box.y > height + 250:
                return
            row = True
        if row and role == "link":
            rect = node.get_extents(Atspi.CoordType.WINDOW)
            x, y = rect.x + rect.width / 2, rect.y + rect.height / 2
            if rect.width > 60 and rect.height > 50 and 0 <= x < width:
                tiles.append((node, x, y, node.get_state_set().contains(state.FOCUSED)))
            return
        if page and role in ("button", "push button", "link", "entry", "password text",
                              "check box", "radio button", "combo box"):
            flags = node.get_state_set()
            if watch and role == "link" and flags.contains(state.FOCUSABLE):
                box = node.get_extents(Atspi.CoordType.WINDOW)
                cx = box.x + box.width / 2
                if not cards and 0 < box.height < 100 and 0 <= cx < width:
                    header_links.append((node, cx, box.y))
                if box.width >= 120 and box.height >= 100 and 0 <= cx < width:
                    if box.y >= height + box.height and any(c[3] for c in cards):
                        scanned = limit
                        return
                    if box.y < height + box.height or flags.contains(state.FOCUSED):
                        cards.append((node, cx, box.y, flags.contains(state.FOCUSED), box.height))
                    return
            if flags.contains(state.SHOWING) and flags.contains(state.FOCUSABLE):
                rect = node.get_extents(Atspi.CoordType.WINDOW)
                x, y = rect.x + rect.width / 2, rect.y + rect.height / 2
                if rect.width > 0 and 0 <= x < width and 0 <= y < height:
                    targets.append((node, x, y, flags.contains(state.FOCUSED), role))
            return
        if not page and role not in ("frame", "panel", "root pane", "scroll pane",
                                     "internal frame", "filler", "section", "grouping",
                                     "page tab", "page tab list", "unknown"):
            return
        for child in node:
            if scanned >= limit:
                break
            walk(child, page, row)

    size = frame.get_extents(Atspi.CoordType.WINDOW)
    width, height = size.width, size.height
    walk(frame)
    current = next((v for v in targets if v[3]), None)
    if cards and (current is None or (current[4] == "link" and key == "Down")):
        dest = watch_target(cards, key, height)
        if dest:
            obj, _, top, focused, h = dest
            if top < 0 or top + h > height:
                obj.scroll_to(Atspi.ScrollType.ANYWHERE)
            if not focused:
                obj.grab_focus()
            return True
        if key == "Up" and header_links:
            x = next((c[1] for c in cards if c[3]), 0)
            link = min(header_links, key=lambda v: abs(v[1]-x))[0]
            link.scroll_to(Atspi.ScrollType.ANYWHERE)
            return link.grab_focus()
        if not targets:
            return True
    tile = next((v for v in tiles if v[3]), None)
    if tiles and (tile or current is None or (key == "Down" and current[2] < 90)):
        visible = [v for v in tiles if 85 < v[2] < height]
        if tile is None and visible:
            return min(visible, key=lambda v: (v[2], v[1]))[0].grab_focus()
        if tile:
            _, x, y, _ = tile
            if key in ("Left", "Right"):
                step = 1 if key == "Right" else -1
                peers = [v for v in tiles if abs(v[2]-y) < 30 and step*(v[1]-x) > 5]
                if peers:
                    return min(peers, key=lambda v: abs(v[1]-x))[0].grab_focus()
                edge = [v for v in targets if v[4] == "button" and abs(v[2]-y) < 30 and step*(v[1]-x)>5]
                return edge[0][0].grab_focus() if edge else True
            else:
                step = 1 if key == "Down" else -1
                peers = [v for v in tiles if step*(v[2]-y) > 30]
                if peers:
                    dest = min(peers, key=lambda v: (round(abs(v[2]-y)/20), abs(v[1]-x)))
                    if dest[2] < 85 or dest[2] >= height-40:
                        dest[0].scroll_to(Atspi.ScrollType.ANYWHERE)
                    return dest[0].grab_focus()
            current = (*tile, "link")
    if current and current[4] in ("entry", "password text", "check box", "button") and key in ("Up", "Down"):
        ordered = [v for v in targets if v[4] != "link"]
        if any(v[4] == "password text" for v in ordered) and current in ordered:
            idx = ordered.index(current) + (1 if key == "Down" else -1)
            if 0 <= idx < len(ordered):
                return ordered[idx][0].grab_focus()
    if not targets and current is None:
        return False
    if current is None:
        first = next((v for v in targets if v[4] != "link"), targets[0])
        return first[0].grab_focus()
    _, x, y, _, role = current
    horizontal = key in ("Left", "Right")
    if horizontal and role in ("entry", "password text"):
        return False
    choices = []
    for obj, tx, ty, focused, _ in targets:
        along, across = (tx-x, ty-y) if horizontal else (ty-y, tx-x)
        if key in ("Left", "Up"):
            along = -along
        if along > 2 and not focused:
            choices.append((along + 3 * abs(across), obj))
    if not choices:
        return False
    return min(choices, key=lambda v: v[0])[1].grab_focus()


def netflix_target(frame, include_tile=False):
    """Only activate a focused carousel link or the Play link in its details dialog."""
    state = Atspi.StateType
    scanned = 0
    tile = None

    def visit(node, page=False, row=False, modal=False):
        nonlocal tile, scanned
        if not node or scanned >= 650:
            return None
        scanned += 1
        role = node.get_role_name()
        if role == "document web":
            if not node.get_state_set().contains(state.SHOWING):
                return None
            page = True
        if page:
            classes = node.get_attributes().get("class", "").split()
            if "watch-video-root" in classes:
                return None
            if "carousel-row" in classes:
                if not include_tile:
                    return None
                area = node.get_extents(Atspi.CoordType.WINDOW)
                if area.y + area.height < 0 or area.y > frame.get_extents(Atspi.CoordType.WINDOW).height:
                    return None
                row = True
            if role == "dialog" and "previewModal--container" in classes:
                modal = True
            if role == "link":
                flags = node.get_state_set()
                if modal and "playLink" in classes and flags.contains(state.SHOWING):
                    return node
                if row and flags.contains(state.FOCUSED):
                    tile = node
                return None
        elif role not in ("frame", "panel", "root pane", "scroll pane", "internal frame",
                          "filler", "section", "grouping", "page tab", "page tab list", "unknown"):
            return None
        for child in node:
            match = visit(child, page, row, modal)
            if match or scanned >= 650:
                return match
        return None

    return visit(frame), tile


def play_details(frame, generation, attempts):
    if generation != command_number:
        return False
    try:
        if not frame.get_state_set().contains(Atspi.StateType.ACTIVE):
            return False
        play, _ = netflix_target(frame)
        if play:
            play.grab_focus()
            play.do_action(0)
        elif attempts > 1:
            GLib.timeout_add(350, play_details, frame, generation, attempts - 1)
    except GLib.Error:
        pass
    return False


command_number = 0
netflix = False
watch = False


def show_home(frame_on):
    frame.active = frame_on
    stack.set_visible_child(frame if frame_on else launcher)
    if frame_on:
        frame.paused = False
        frame.due = 0
        frame.tick()
    else:
        buttons[0].grab_focus()


def frame_key(name):
    if name in ("Right", "Next", "Left", "Previous"):
        frame.advance(1 if name in ("Right", "Next") else -1)
    elif name == "PlayPause":
        frame.paused = not frame.paused
        frame.due = __import__("time").monotonic() + 30
        frame.tick()
    else:
        show_home(False)
    return True


def press(name, text):
    global profile_mode, command_number
    if name != "Move":
        command_number += 1
    if window.is_active() or not player:
        if not window.is_active():
            return False
        if frame.active:
            return frame_key(name)
        index = next((i for i, b in enumerate(buttons) if b.has_focus()), 0)
        if name in ("Left", "Up", "Previous", "Right", "Down", "Next"):
            step = -1 if name in ("Left", "Up", "Previous") else 1
            if name in ("Up", "Down"):
                step *= columns
            buttons[(index + step) % len(buttons)].grab_focus()
        elif name == "Select":
            buttons[index].emit("clicked")
        else:
            return False
        return True

    # Chromium creates its own app scope. Check the live MainPID before
    # trusting that window, without granting access to unrelated browsers.
    main_pid = subprocess.run(
        ["systemctl", "--user", "show", "--value", "-p", "MainPID", "sofahelm-player.service"],
        capture_output=True, text=True, timeout=2).stdout.strip()

    def owns(pid):
        if pid > 0 and str(pid) == main_pid:
            return True
        try:
            return pathlib.Path(f"/proc/{pid}/cgroup").read_text().strip().endswith("/sofahelm-player.service")
        except OSError:
            return False

    browser_window = next((w for app in Atspi.get_desktop(0) if owns(app.get_process_id())
                  for w in app if w.get_state_set().contains(Atspi.StateType.ACTIVE)), None)
    if browser_window is None:
        return False
    if name == "Select" and netflix:
        play, tile = netflix_target(browser_window, include_tile=True)
        if play:
            play.grab_focus()
            return play.do_action(0)
        if tile:
            if not tile.do_action(0):
                return False
            GLib.timeout_add(400, play_details, browser_window, command_number, 6)
            return True
    if navigate(browser_window, name):
        return True
    if profile_mode and name in ("Left", "Right"):
        name = "Previous" if name == "Left" else "Next"
    if name in ("Select", "Click"):
        profile_mode = False
    return send_input(name, text)


def send_input(name, text=""):
    bus = Gio.bus_get_sync(Gio.BusType.SESSION)
    dest = "org.gnome.Mutter.RemoteDesktop"

    def call(path, method, args=None):
        iface = dest if method == "CreateSession" else dest + ".Session"
        return bus.call_sync(dest, path, iface, method, args, None, 0, 1500, None).unpack()

    path = call("/org/gnome/Mutter/RemoteDesktop", "CreateSession")[0]
    try:
        call(path, "Start")
        if name in ("Mute", "VolumeDown", "VolumeUp"):
            # Route through GNOME so the shell owns the fullscreen volume OSD.
            code = {"Mute": 113, "VolumeDown": 114, "VolumeUp": 115}[name]
            for state in (True, False):
                call(path, "NotifyKeyboardKeycode", GLib.Variant("(ub)", (code, state)))
        elif name == "Move":
            dx, dy = json.loads(text)
            call(path, "NotifyPointerMotionRelative", GLib.Variant("(dd)", (dx, dy)))
        elif name == "Click":
            for state in (True, False):
                call(path, "NotifyPointerButton", GLib.Variant("(ib)", (272, state)))
        else:
            groups = [(Gdk.unicode_to_keyval(ord(c)),) for c in text] if name == "Type" else [KEYS[name]]
            for group in groups:
                for key in group:
                    call(path, "NotifyKeyboardKeysym", GLib.Variant("(ub)", (key, True)))
                for key in reversed(group):
                    call(path, "NotifyKeyboardKeysym", GLib.Variant("(ub)", (key, False)))
    finally:
        call(path, "Stop")
    return True


def dispatch(name, text=""):
    global player, profile_mode, netflix, command_number, watch
    command_number += 1
    if name in ("Home", "Frame", "Launcher", "Sequence", "Shuffle", "Moments"):
        stop_player()
        if name in ("Sequence", "Shuffle", "Moments"):
            frame.mode = name
            frame.history.clear()
            frame.index = -1
        show_home(name != "Launcher")
        window.present()
    elif name in ("Netflix", "Viki", "Jellyfin", "Photos", "Watch", "SwitchWatch", "SwitchPhotos", "Search", "NetflixSearch", "JellyfinSearch"):
        name = name.removeprefix("Switch")
        url = {"Netflix": "https://www.netflix.com/browse", "Viki": "https://www.viki.com/", **sites}.get(name)
        if name == "JellyfinSearch":
            url = sites["Jellyfin"].rstrip("/") + "/web/#/search.html?" + urlencode({"query": text}, quote_via=quote)
        if name == "NetflixSearch":
            url = "https://www.netflix.com/search?" + urlencode({"q": text})
        if name == "Search":
            url = "https://www.viki.com/search?" + urlencode({"q": text})
        stop_player()
        frame.active = False
        watch = name == "Watch"
        netflix = profile_mode = name in ("Netflix", "NetflixSearch")
        properties = []
        browser = ["/usr/bin/firefox", "--no-remote", "--kiosk", url]
        if name in ("Watch", "Photos"):
            profile = runtime / "sofahelm-private"
            properties = ["--property=RuntimeDirectory=sofahelm-private",
                          "--property=RuntimeDirectoryMode=0700"]
            browser = [shutil.which("chromium-browser") or "/usr/bin/chromium",
                       "--user-data-dir=" + str(profile), "--no-first-run",
                       "--incognito", "--password-store=basic", "--disable-sync",
                       "--disable-notifications", "--no-default-browser-check",
                       "--force-renderer-accessibility", "--force-device-scale-factor=1.5",
                       "--ozone-platform=wayland", "--kiosk", url]
        subprocess.run(["systemd-run", "--user", "--quiet", "--collect",
                        "--unit=sofahelm-player", "--service-type=exec",
                        "--property=PartOf=sofahelm.service", "--property=ExitType=cgroup",
                        "--description=SofaHelm browser", "--property=KillMode=mixed", "--property=TimeoutStopSec=8", "--property=StandardOutput=null",
                        "--property=StandardError=null", *properties, *browser], check=True, timeout=4)
        player = True
        if name == "Photos":
            watcher = subprocess.Popen(["/usr/bin/python3", str(pathlib.Path(__file__).with_name("immich_notice.py"))])
            threading.Thread(target=watcher.wait, daemon=True).start()
    elif name in ("Mute", "VolumeUp", "VolumeDown"):
        send_input(name)
    return False


class Remote(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.path != "/":
            return self.send_error(404)
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(b"""<!doctype html><meta name="viewport" content="width=device-width, initial-scale=1">
<title>SofaHelm</title><style>body{background:#10242c;color:white;font:20px system-ui;margin:8%}
button{padding:22px;margin:6px;border-radius:18px;background:#a0f4dc;font:inherit}</style>
<h1>SofaHelm</h1><p>Living room</p><main></main><output></output>
<script>const key=location.hash.slice(1);history.replaceState(null,'','/');
for(const name of ['Netflix','Viki','VolumeDown','VolumeUp','Home','Mute']){
const b=document.createElement('button');b.textContent=name;
b.onclick=async()=>{let out=document.querySelector('output');try{
let res=await fetch('/'+name,{method:'POST',headers:{Authorization:'Bearer '+key}});
out.textContent=res.ok?'Sent '+name:'Reopen the session link'}catch{out.textContent='Disconnected'}};
document.querySelector('main').append(b)}</script>""")

    def do_POST(self):
        if not hmac.compare_digest(self.headers.get("Authorization", "").encode(),
                                   ("Bearer " + token).encode()):
            return self.send_error(403)
        if self.path[1:] not in actions:
            return self.send_error(404)
        GLib.idle_add(dispatch, self.path[1:])
        self.send_response(202)
        self.end_headers()


def show_code(code):
    if not code:
        frame.qr.clear()
        picture.clear()
        caption.set_text("Connecting to room controller…")
        return False
    raw = subprocess.check_output(["qrencode", "-s", "7", "-o", "-"],
                                  input=(sites["Hub"] + "/#" + code).encode())
    loader = GdkPixbuf.PixbufLoader.new_with_type("png")
    loader.write(raw)
    loader.close()
    texture = Gdk.Texture.new_for_pixbuf(loader.get_pixbuf())
    picture.set_from_paintable(texture)
    frame.qr.set_from_paintable(texture)
    caption.set_text("Scan to control this TV or search by phone")
    return False


async def run_agent():
    credential = pathlib.Path("/etc/sofahelm.key").read_text().strip()
    url = "wss://" + sites["Hub"].split("://")[1] + "/agent"
    delay = 1
    async with aiohttp.ClientSession() as client:
        while True:
            try:
                async with client.ws_connect(url, heartbeat=15, max_msg_size=4096,
                        headers={"Authorization": "Bearer " + credential}) as ws:
                    delay = 1
                    async for msg in ws:
                        data = msg.json()
                        if "qr" in data:
                            GLib.idle_add(show_code, data["qr"])
                            continue
                        loop = asyncio.get_running_loop()
                        done = loop.create_future()

                        def handle(event=data, result=done):
                            ok = False
                            try:
                                if event["action"] in KEYS or event["action"] in ("Move", "Click", "Type"):
                                    ok = press(event["action"], event.get("text", ""))
                                elif event["action"] in actions + ["Search", "NetflixSearch", "JellyfinSearch", "SwitchWatch", "SwitchPhotos", "Frame", "Launcher", "Sequence", "Shuffle", "Moments"]:
                                    dispatch(event["action"], event.get("text", ""))
                                    ok = True
                            finally:
                                loop.call_soon_threadsafe(result.set_result, ok)
                            return False

                        GLib.idle_add(handle)
                        await ws.send_json({"id": data["id"], "ok": await done})
            except (aiohttp.ClientError, OSError, ValueError, TypeError):
                pass
            GLib.idle_add(show_code, None)
            await asyncio.sleep(delay)
            delay = min(30, delay * 2)


def activate(app):
    global window, picture, caption, frame, stack, launcher
    window = Gtk.ApplicationWindow(application=app, title="SofaHelm")
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=19,
                  halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
    title = Gtk.Label()
    title.set_markup('<span size="48000" weight="bold">SofaHelm</span>')
    box.append(title)
    box.append(Gtk.Label(label="LIVING ROOM    /    Select an app"))
    grid = Gtk.Grid(column_spacing=24, row_spacing=24, column_homogeneous=True)
    box.append(grid)
    for index, name in enumerate(actions):
        button = Gtk.Button(label={"Photos": "Immich", "VolumeDown": "Volume −", "VolumeUp": "Volume +"}.get(name, name))
        button.set_size_request(310 if columns == 3 else 364, 154 if index < 6 else 112)
        button.connect("clicked", lambda _, n=name: dispatch(n))
        buttons.append(button)
        grid.attach(button, index % columns, index // columns, 1, 1)
    window.connect("close-request", lambda *_: True)
    row = Gtk.Box(spacing=90, halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
    row.append(box)
    if "Hub" in sites:
        phone = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=24,
                        valign=Gtk.Align.CENTER)
        picture = Gtk.Image(pixel_size=410)
        caption = Gtk.Label(label="Connecting to room controller…")
        caption.set_wrap(True)
        caption.set_max_width_chars(29)
        caption.set_justify(Gtk.Justification.CENTER)
        phone.append(picture)
        phone.append(caption)
        row.append(phone)
        threading.Thread(target=lambda: asyncio.run(run_agent()), daemon=True).start()
    launcher = row
    frame = Frame(sites.get("Hub"), lambda: show_home(False))
    stack = Gtk.Stack()
    stack.add_child(frame)
    stack.add_child(launcher)
    window.set_child(stack)
    click = Gtk.GestureClick()
    click.connect("released", lambda *_: show_home(False))
    frame.add_controller(click)
    keys = Gtk.EventControllerKey()
    def local_key(_, k, *args):
        if k == Gdk.KEY_Escape:
            dispatch("Home")
            return True
        if frame.active:
            return frame_key({Gdk.KEY_Left: "Left", Gdk.KEY_Right: "Right",
                              Gdk.KEY_space: "PlayPause"}.get(k, "Select"))
        return False
    keys.connect("key-pressed", local_key)
    window.add_controller(keys)
    style = Gtk.CssProvider()
    style.load_from_string("""
        window {background: #0b1922; color: #effbf9;}
        label {font-size: 26px;}
        .photo-caption {background: rgba(6,16,24,0.68); color: white; border-radius: 18px; padding: 14px 24px; font-size: 29px; font-weight: 600;}
        .clock {background: rgba(6,16,24,0.62); border-radius: 25px; padding: 18px 32px;}
        .clock label {color: #ffffff; text-shadow: 0 1px 4px #000000;}
        .clock label:last-child {font-size: 19px; color: #a9ecdb;}
        button {background: #203747; color: #effbf9; font-weight: bold; border-radius: 24px;}
        button label {font-size: 36px;}
        button:focus {background: #82f2cd; color: #092520; outline: 6px solid #24ae92; outline-offset: 3px;}
    """)
    Gtk.StyleContext.add_provider_for_display(window.get_display(), style, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    window.fullscreen()
    window.present()
    show_home(True)


os.umask(0o077)
subprocess.run(["gdbus", "call", "--session", "--dest", "org.a11y.Bus", "--object-path",
                "/org/a11y/bus", "--method", "org.freedesktop.DBus.Properties.Set",
                "org.a11y.Status", "IsEnabled", "<true>"], timeout=5)
Atspi.init()
for schema, key, value in [
    ("desktop.session", "idle-delay", "0"),
    ("settings-daemon.plugins.power", "sleep-inactive-ac-type", "nothing"),
    ("desktop.screensaver", "lock-enabled", "false"),
]:
    subprocess.run(["gsettings", "set", "org.gnome." + schema, key, value])
if os.environ.get("SOFAHELM_MIRROR") != "1" and any(p.read_text().strip() == "connected" for p in pathlib.Path("/sys/class/drm").glob("card*-HDMI-A-1/status")):
    subprocess.run(["gdctl", "set", "-L", "--primary", "--scale", "1", "-M", "HDMI-1"])
server = ThreadingHTTPServer(("127.0.0.1", port), Remote)
(runtime / "sofahelm.url").write_text(f"http://127.0.0.1:{port}/#{token}\n")
threading.Thread(target=server.serve_forever, daemon=True).start()
app = Gtk.Application(application_id="org.sofahelm.Pilot")
app.connect("activate", activate)
app.run()
