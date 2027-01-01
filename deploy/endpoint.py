#!/usr/bin/python3
"""GNOME pilot. Remote access is restricted to an authenticated SSH tunnel."""
import asyncio
import json
from urllib.parse import urlencode
import aiohttp
import hmac
import os
import pathlib
import pwd
import secrets
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

if pwd.getpwuid(os.getuid()).pw_name != "sofahelm":
    raise SystemExit

import gi
gi.require_version("Gtk", "4.0")
from gi.repository import Gtk, GLib, Gdk, GdkPixbuf

runtime = pathlib.Path(os.environ["XDG_RUNTIME_DIR"])
token = secrets.token_urlsafe(32)
actions = ["Netflix", "Viki", "Home", "Mute", "Sound"]
config = pathlib.Path("/etc/sofahelm-sites.json")
sites = json.loads(config.read_text()) if config.exists() else {}
if sites:
    assert all(url.startswith("https://") for url in sites.values())
    actions.extend(["Jellyfin", "Photos"])
player = None
port = 18746


def dispatch(name, text=""):
    global player
    if name == "Home":
        if player and player.poll() is None:
            player.terminate()
            threading.Thread(target=player.wait, daemon=True).start()
        window.present()
    elif name in ("Netflix", "Viki", "Jellyfin", "Photos", "Search", "NetflixSearch"):
        url = {"Netflix": "https://www.netflix.com/browse", "Viki": "https://www.viki.com/", **sites}.get(name)
        if name == "NetflixSearch":
            url = "https://www.netflix.com/search?" + urlencode({"q": text})
        if name == "Search":
            url = "https://www.viki.com/search?" + urlencode({"q": text})
        if player and player.poll() is None:
            player.terminate()
            player.wait(timeout=4)
        player = subprocess.Popen(["firefox", "--no-remote", "--kiosk", url])
    elif name == "Mute":
        subprocess.Popen(["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "toggle"])
    elif name == "Sound":
        subprocess.Popen(["gnome-control-center", "sound"])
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
for(const name of ['Netflix','Viki','Sound','Home','Mute']){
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
        picture.clear()
        caption.set_text("Connecting to room controller…")
        return False
    raw = subprocess.check_output(["qrencode", "-s", "7", "-o", "-"],
                                  input=(sites["Hub"] + "/#" + code).encode())
    loader = GdkPixbuf.PixbufLoader.new_with_type("png")
    loader.write(raw)
    loader.close()
    picture.set_from_pixbuf(loader.get_pixbuf())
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
                                if event["action"] in actions + ["Search", "NetflixSearch"]:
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
    global window, picture, caption
    window = Gtk.ApplicationWindow(application=app, title="SofaHelm")
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=19,
                  halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
    title = Gtk.Label()
    title.set_markup('<span size="48000" weight="bold">SofaHelm</span>')
    box.append(title)
    box.append(Gtk.Label(label="LIVING ROOM    /    Select an app"))
    for name in actions:
        button = Gtk.Button(label=name)
        button.set_size_request(460, 68)
        button.connect("clicked", lambda _, n=name: dispatch(n))
        box.append(button)
    window.connect("close-request", lambda *_: True)
    row = Gtk.Box(spacing=90, halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
    row.append(box)
    if "Hub" in sites:
        phone = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=24,
                        valign=Gtk.Align.CENTER)
        picture = Gtk.Image(pixel_size=350)
        caption = Gtk.Label(label="Connecting to room controller…")
        phone.append(picture)
        phone.append(caption)
        row.append(phone)
        threading.Thread(target=lambda: asyncio.run(run_agent()), daemon=True).start()
    window.set_child(row)
    keys = Gtk.EventControllerKey()
    keys.connect("key-pressed", lambda _, k, *args: dispatch("Home") if k == Gdk.KEY_Escape else False)
    window.add_controller(keys)
    window.fullscreen()
    window.present()


os.umask(0o077)
for schema, key, value in [
    ("desktop.session", "idle-delay", "0"),
    ("settings-daemon.plugins.power", "sleep-inactive-ac-type", "nothing"),
    ("desktop.screensaver", "lock-enabled", "false"),
]:
    subprocess.run(["gsettings", "set", "org.gnome." + schema, key, value])
if any(p.read_text().strip() == "connected" for p in pathlib.Path("/sys/class/drm").glob("card*-HDMI-A-1/status")):
    subprocess.run(["gdctl", "set", "-L", "--primary", "--scale", "1", "-M", "HDMI-1"])
server = ThreadingHTTPServer(("127.0.0.1", port), Remote)
(runtime / "sofahelm.url").write_text(f"http://127.0.0.1:{port}/#{token}\n")
threading.Thread(target=server.serve_forever, daemon=True).start()
app = Gtk.Application(application_id="org.sofahelm.Pilot")
app.connect("activate", activate)
app.run()
