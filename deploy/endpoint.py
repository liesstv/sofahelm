#!/usr/bin/python3
"""GNOME pilot. Remote access is restricted to an authenticated SSH tunnel."""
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
from gi.repository import Gtk, GLib, Gdk

runtime = pathlib.Path(os.environ["XDG_RUNTIME_DIR"])
token = secrets.token_urlsafe(32)
actions = ["Viki", "Sound", "Home", "Mute"]
player = None
port = 18746


def dispatch(name):
    global player
    if name == "Home":
        if player and player.poll() is None:
            player.terminate()
            threading.Thread(target=player.wait, daemon=True).start()
        window.present()
    elif name == "Viki":
        if not player or player.poll() is not None:
            player = subprocess.Popen(["firefox", "--no-remote", "--kiosk",
                                       "https://www.viki.com/"])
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
for(const name of ['Viki','Sound','Home','Mute']){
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


def activate(app):
    global window
    window = Gtk.ApplicationWindow(application=app, title="SofaHelm")
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=28,
                  halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
    title = Gtk.Label()
    title.set_markup('<span size="48000" weight="bold">SofaHelm</span>')
    box.append(title)
    box.append(Gtk.Label(label="LIVING ROOM    /    Select an app"))
    for name in actions:
        button = Gtk.Button(label=name)
        button.set_size_request(480, 78)
        button.connect("clicked", lambda _, n=name: dispatch(n))
        box.append(button)
    window.connect("close-request", lambda *_: True)
    window.set_child(box)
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
