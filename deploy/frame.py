"""TV-only frame. Keep decoded pictures in RAM, never expose them to paired phones."""
import asyncio
from datetime import datetime
from io import BytesIO
from pathlib import Path
import threading
import time
from urllib.parse import unquote

import aiohttp
from PIL import Image, ImageOps, ImageFilter
from gi.repository import Gtk, GLib, Gdk


class Frame(Gtk.Overlay):
    def __init__(self, hub, open_apps):
        super().__init__()
        self.hub = hub
        self.open_apps = open_apps
        self.mode = "Default"
        self.paused = self.busy = False
        self.pending_step = None
        self.active = False
        self.history = []
        self.index = -1
        self.due = 0
        self.slides = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE,
                                transition_duration=1100, hexpand=True, vexpand=True)
        self.set_child(self.slides)
        self.images = [Gtk.Picture(can_shrink=True, content_fit=Gtk.ContentFit.COVER) for _ in range(2)]
        for image in self.images:
            self.slides.add_child(image)
        self.info = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, halign=Gtk.Align.START,
                            valign=Gtk.Align.END, margin_start=72, margin_bottom=64)
        self.info.add_css_class("clock")
        self.add_overlay(self.info)
        self.clock = Gtk.Label(xalign=0)
        self.date = Gtk.Label(xalign=0)
        self.hint = Gtk.Label(xalign=0, margin_top=10)
        for label in (self.clock, self.date, self.hint):
            self.info.append(label)
        self.caption = Gtk.Label(halign=Gtk.Align.START, valign=Gtk.Align.START,
                                 margin_start=72, margin_top=56, visible=False,
                                 max_width_chars=52, wrap=True, xalign=0)
        self.caption.add_css_class("photo-caption")
        self.add_overlay(self.caption)
        self.qr = Gtk.Image(pixel_size=218, halign=Gtk.Align.END, valign=Gtk.Align.END,
                            margin_end=64, margin_bottom=64)
        self.add_overlay(self.qr)
        GLib.timeout_add_seconds(1, self.tick)

    def tick(self):
        now = datetime.now().astimezone()
        self.clock.set_markup('<span size="64000" weight="bold">' + now.strftime("%-I:%M %p") + '</span>')
        self.date.set_label(now.strftime("%A, %B %-d"))
        self.hint.set_label(("Paused   ·   " if self.paused else "") + "Select for apps")
        if self.active and not self.paused and not self.busy and time.monotonic() >= self.due:
            self.advance(1)
        return True

    def advance(self, step):
        if self.busy:
            self.pending_step = step
            return
        self.due = time.monotonic() + 30
        if self.history and (step < 0 or self.index < len(self.history)-1):
            self.index = max(0, self.index + step)
            self.display()
            return
        self.busy = True
        threading.Thread(target=self.load, args=(self.mode,), daemon=True).start()

    async def fetch(self, mode):
        key = Path("/etc/sofahelm.key").read_text().strip()
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=14)) as client:
            async with client.get(self.hub + "/frame", params={"mode": mode},
                                  headers={"Authorization": "Bearer " + key},
                                  allow_redirects=False) as response:
                if response.status == 200:
                    return (BytesIO(await response.read()), unquote(response.headers.get("X-Frame-Caption", "")),
                            response.headers.get("X-Frame-Asset", ""))

    def load(self, mode):
        result = None
        try:
            try:
                src = asyncio.run(self.fetch(mode)) if self.hub else None
            except (aiohttp.ClientError, OSError):
                src = None
            if src:
                src, caption, asset = src
                with Image.open(src) as raw:
                    photo = ImageOps.exif_transpose(raw).convert("RGB")
                size = (1920, 1080)
                back = ImageOps.fit(photo, (384, 216)).filter(ImageFilter.GaussianBlur(16))
                canvas = back.resize(size)
                photo = ImageOps.contain(photo, size)
                canvas.paste(photo, ((1920-photo.width)//2, (1080-photo.height)//2))
                buf = BytesIO()
                canvas.save(buf, "JPEG", quality=91)
                result = buf.getvalue(), caption, asset
        finally:
            GLib.idle_add(self.ready, mode, result)

    def ready(self, mode, result):
        self.busy = False
        if mode == self.mode and result and self.active:
            self.history = self.history[-4:] + [result]
            self.index = len(self.history)-1
            self.display()
        step, self.pending_step = self.pending_step, None
        if step and mode == self.mode and self.active:
            self.advance(step)
        return False

    def display(self):
        image = self.images[1] if self.slides.get_visible_child() == self.images[0] else self.images[0]
        data, caption, _ = self.history[self.index]
        self.caption.set_label(caption)
        self.caption.set_visible(bool(caption))
        image.set_paintable(Gdk.Texture.new_from_bytes(GLib.Bytes.new(data)))
        self.slides.set_visible_child(image)
        print("Immich preview displayed", flush=True)

    def target(self):
        if not self.active or self.busy or not self.history or self.slides.get_transition_running():
            return False
        self.due = time.monotonic() + 30
        return self.history[self.index][2] or False

    def archived(self, asset):
        if not self.history:
            return True
        current = self.history[self.index]
        if current[2] == asset:
            self.history.clear()
            self.index = -1
            for image in self.images:
                image.set_paintable(None)
            self.caption.set_visible(False)
            if self.active:
                self.advance(1)
        else:
            self.history = [item for item in self.history if item[2] != asset]
            self.index = self.history.index(current)
        return True
