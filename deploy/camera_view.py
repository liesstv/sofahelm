"""Independent TV camera window. No credentials or video are sent to the phone."""
import asyncio
import json
from pathlib import Path
import threading
from urllib.parse import unquote

import aiohttp
import gi
gi.require_version("Gtk","4.0")
from gi.repository import Gtk,GLib,Gdk


class Overlay:
    def __init__(self):
        self.window=None
        self.current=None
        self.frames=0

    def render(self, name="", ring=False, remaining=0, data=b""):
        if self.window and self.current!=(name,ring):
            self.window.destroy()
            self.window=None
        if not name:
            return False
        if self.window is None:
            self.current=(name,ring)
            self.window=Gtk.Window(application=app,title="SofaHelm camera",decorated=False,resizable=False)
            self.window.set_hide_on_close(True)
            self.window.set_focusable(False)
            box=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=8)
            box.add_css_class("camera")
            self.caption=Gtk.Label()
            self.picture=Gtk.Picture()
            self.picture.set_can_shrink(True)
            self.picture.set_content_fit(Gtk.ContentFit.CONTAIN)
            self.picture.set_size_request(*( (640,480) if ring else (1536,864) if name=="All cameras" else (1040,640) ))
            box.append(self.caption)
            box.append(self.picture)
            self.window.set_child(box)
            self.window.present()
            self.frames=0
        heading="Doorbell" if ring else name
        if data:
            self.picture.set_paintable(Gdk.Texture.new_from_bytes(GLib.Bytes.new(data)))
            self.frames+=1
            if self.frames in (1,10):
                print("Camera frames displayed",self.frames,flush=True)
        else:
            self.picture.set_paintable(None)
        self.caption.set_text(heading+"   ·   "+(str(remaining)+"s" if data else "Connecting…"))
        return False


async def watch(view):
    hub=json.loads(Path("/etc/sofahelm-sites.json").read_text())["Hub"]
    key=Path("/etc/sofahelm.key").read_text().strip()
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=4)) as session:
        while True:
            delay=1
            try:
                async with session.get(hub.rstrip("/")+"/camera",headers={"Authorization":"Bearer "+key},
                                       allow_redirects=False) as r:
                    if r.status==200 and r.headers.get("X-Camera"):
                        GLib.idle_add(view.render,unquote(r.headers["X-Camera"]),r.headers.get("X-Ring")=="1",
                                      int(r.headers["X-Remaining"]),await r.read())
                        delay=.12
                    else:
                        GLib.idle_add(view.render)
                        if r.status!=204:
                            delay=10
            except (aiohttp.ClientError,asyncio.TimeoutError,ValueError,KeyError):
                GLib.idle_add(view.render)
                delay=3
            await asyncio.sleep(delay)


def start(app):
    app.hold()
    css=Gtk.CssProvider()
    css.load_from_data(b".camera {background:#091a22;color:#bcffe8;padding:16px;font-size:24px;font-weight:bold;}")
    Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(),css,Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    threading.Thread(target=asyncio.run,args=(watch(Overlay()),),daemon=True).start()


app=Gtk.Application(application_id="org.sofahelm.Camera")
app.connect("activate",start)
app.run(None)
