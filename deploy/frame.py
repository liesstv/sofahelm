"""TV-only frame. Keep decoded pictures in RAM, never expose them to paired phones."""

import asyncio
import json
from datetime import datetime
from io import BytesIO
from pathlib import Path
import threading
import time
from urllib.parse import unquote

import aiohttp
from PIL import Image, ImageOps, ImageFilter
import gi
gi.require_version("Graphene", "1.0")
from gi.repository import Gtk, GLib, Gdk, Graphene


class Slide(Gtk.Widget):
    """Draw a single GPU texture. All status overlays remain stationary."""
    def __init__(self):
        super().__init__(hexpand=True, vexpand=True)
        self.set_overflow(Gtk.Overflow.HIDDEN)
        self.texture = None
        self.progress = 0
        self.animate = False
        self.moving = False

    def set_paintable(self, texture):
        self.texture = texture
        self.progress = 0
        self.moving = self.animate = False
        self.queue_draw()

    def do_snapshot(self, snapshot):
        if self.texture is None:
            return
        width, height = self.get_width(), self.get_height()
        ratio = self.texture.get_width()/self.texture.get_height()
        u = self.progress
        t = u*u*(3-2*u)
        if ratio >= 2.2:
            w = max(width, height*ratio) if self.animate else width
            h = w/ratio
            x = (width-w)*t
        else:
            w = width*(1+.04*t)
            h = height*(1+.04*t)
            x = (width-w)*.5
        bounds = Graphene.Rect()
        bounds.init(x, (height-h)/2, w, h)
        snapshot.append_texture(self.texture, bounds)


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
        self.slides = Gtk.Stack(
            transition_type=Gtk.StackTransitionType.CROSSFADE,
            transition_duration=1100,
            hexpand=True,
            vexpand=True,
        )
        self.set_child(self.slides)
        self.images = [
            Slide()
            for _ in range(2)
        ]
        for image in self.images:
            self.slides.add_child(image)
        self.info = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            halign=Gtk.Align.START,
            valign=Gtk.Align.END,
            margin_start=72,
            margin_bottom=64,
        )
        self.info.add_css_class("clock")
        self.add_overlay(self.info)
        self.clock = Gtk.Label(xalign=0)
        self.date = Gtk.Label(xalign=0)
        self.hint = Gtk.Label(xalign=0, margin_top=10)
        for label in (self.clock, self.date, self.hint):
            self.info.append(label)
        self.caption = Gtk.Label(
            halign=Gtk.Align.START,
            valign=Gtk.Align.START,
            margin_start=72,
            margin_top=56,
            visible=False,
            max_width_chars=40,
            wrap=True,
            xalign=0,
        )
        self.caption.add_css_class("photo-caption")
        self.add_overlay(self.caption)
        self.qr = Gtk.Image(
            pixel_size=306,
            halign=Gtk.Align.END,
            valign=Gtk.Align.END,
            margin_end=64,
            margin_bottom=64,
        )
        self.add_overlay(self.qr)
        self.options = dict.fromkeys(
            ("clock", "photo", "weather", "rain", "solar", "qr", "motion"), True
        )
        self.path = Path.home() / ".local/state/sofahelm/frame.json"
        try:
            saved = json.loads(self.path.read_text())
            if isinstance(saved, dict):
                self.options.update(
                    {
                        k: v
                        for k, v in saved.items()
                        if k in self.options and type(v) is bool
                    }
                )
        except (OSError, ValueError):
            pass
        self.unpaired = True
        self.summary = {}
        self.house = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=8,
            halign=Gtk.Align.END,
            valign=Gtk.Align.START,
            margin_end=64,
            margin_top=56,
        )
        self.house.add_css_class("house")
        self.labels = {k: Gtk.Label(xalign=1) for k in ("weather", "rain", "solar")}
        for label in self.labels.values():
            self.house.append(label)
        self.add_overlay(self.house)
        self.refresh_info()
        self.refresh_house()
        GLib.timeout_add_seconds(180, self.refresh_house)
        self.slide_count = 0
        self.last_motion = time.monotonic()
        GLib.timeout_add(40, self.move_slide)
        GLib.timeout_add_seconds(1, self.tick)

    def move_slide(self):
        now = time.monotonic()
        elapsed = min(.1, now-self.last_motion)
        self.last_motion = now
        slide = self.slides.get_visible_child()
        if not self.active or not slide or not slide.moving:
            return True
        if not self.options["motion"]:
            slide.progress = 0
            slide.animate = slide.moving = False
            slide.queue_draw()
        elif not self.paused and self.get_mapped():
            slide.progress = min(1, slide.progress+elapsed/28)
            slide.moving = slide.progress < 1
            slide.queue_draw()
        return True

    def settings(self, text=None):
        if text is not None:
            try:
                new = json.loads(text)
                if (
                    not isinstance(new, dict)
                    or new.keys() != self.options.keys()
                    or any(type(v) is not bool for v in new.values())
                ):
                    return False
                self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                tmp = self.path.with_suffix(".tmp")
                tmp.write_text(json.dumps(new))
                tmp.replace(self.path)
                self.options = new
                self.refresh_info()
            except (OSError, ValueError):
                return False
        return self.options

    def refresh_info(self):
        opts = self.options
        self.info.set_visible(opts["clock"])
        self.qr.set_visible(opts["qr"] or self.unpaired)
        caption = self.history[self.index][1] if self.history else ""
        self.caption.set_label(caption)
        self.caption.set_visible(bool(caption and opts["photo"]))
        d = self.summary
        self.house.set_visible(False)
        if not d or abs(time.time() - d.get("at", 0)) > 1200:
            return
        try:
            temp = (
                f"{d['temp']}{d['unit']}   {d['condition'].replace('-', ' ').title()}"
            )
            if "high" in d:
                temp += f"   ↑{d['high']}°  ↓{d['low']}°"
            rain = ""
            if "rain" in d:
                moment = datetime.fromtimestamp(d["rain"]).astimezone()
                now = datetime.now().astimezone()
                day = (moment.date() - now.date()).days
                when = (
                    "today"
                    if day == 0
                    else "tomorrow"
                    if day == 1
                    else moment.strftime("%a")
                )
                rain = (
                    "Rain now"
                    if moment <= now
                    else f"Rain {when} around {moment.strftime('%-I %p')}"
                )
            elif d.get("dry"):
                rain = "No rain forecast for 48 hours"
            solar = f"Solar today   {d['daily']:.2f} kWh" if "daily" in d else ""
            if solar:
                solar += f"  ·  ≈ ${d['daily'] * 0.192:.2f}"
            if solar and "power" in d:
                solar += f"  ·  {d['power']:.1f} kW now"
            for key, value in [("weather", temp), ("rain", rain), ("solar", solar)]:
                self.labels[key].set_label(value)
                self.labels[key].set_visible(bool(opts[key] and value))
            self.house.set_visible(any(l.get_visible() for l in self.labels.values()))
        except (KeyError, TypeError, ValueError):
            pass

    def update_summary(self, data):
        self.summary = data
        self.refresh_info()
        return False

    async def read_house(self):
        key = Path("/etc/sofahelm.key").read_text().strip()
        async with aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=8)
        ) as client:
            async with client.get(
                self.hub + "/house",
                headers={"Authorization": "Bearer " + key},
                allow_redirects=False,
            ) as r:
                return await r.json() if r.status == 200 else {}

    def refresh_house(self):
        def worker():
            try:
                GLib.idle_add(self.update_summary, asyncio.run(self.read_house()))
            except (OSError, ValueError, aiohttp.ClientError):
                GLib.idle_add(self.update_summary, {})

        if self.hub:
            threading.Thread(target=worker, daemon=True).start()
        return True

    def tick(self):
        now = datetime.now().astimezone()
        self.clock.set_markup(
            '<span size="64000" weight="bold">' + now.strftime("%-I:%M %p") + "</span>"
        )
        self.date.set_label(now.strftime("%A, %B %-d"))
        self.hint.set_label(
            ("Paused   ·   " if self.paused else "") + "Select for apps"
        )
        if (
            self.active
            and not self.paused
            and not self.busy
            and time.monotonic() >= self.due
        ):
            self.advance(1)
        return True

    def advance(self, step):
        if self.busy:
            self.pending_step = step
            return
        self.due = time.monotonic() + 30
        if self.history and (step < 0 or self.index < len(self.history) - 1):
            self.index = max(0, self.index + step)
            self.display()
            return
        self.busy = True
        threading.Thread(target=self.load, args=(self.mode,), daemon=True).start()

    async def fetch(self, mode):
        key = Path("/etc/sofahelm.key").read_text().strip()
        async with aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=14)
        ) as client:
            async with client.get(
                self.hub + "/frame",
                params={"mode": mode},
                headers={"Authorization": "Bearer " + key},
                allow_redirects=False,
            ) as response:
                if response.status == 200:
                    return (
                        BytesIO(await response.read()),
                        unquote(response.headers.get("X-Frame-Caption", "")),
                        response.headers.get("X-Frame-Asset", ""),
                    )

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
                panorama = None
                if photo.width >= 2.2*photo.height:
                    panorama = ImageOps.contain(photo, (4096,1080))
                size = (1920, 1080)
                back = ImageOps.fit(photo, (384, 216)).filter(
                    ImageFilter.GaussianBlur(16)
                )
                canvas = back.resize(size)
                photo = ImageOps.contain(photo, size)
                canvas.paste(
                    photo, ((1920 - photo.width) // 2, (1080 - photo.height) // 2)
                )
                buf = BytesIO()
                if panorama:
                    canvas = panorama
                canvas.save(buf, "JPEG", quality=91)
                result = buf.getvalue(), caption, asset
        finally:
            GLib.idle_add(self.ready, mode, result)

    def ready(self, mode, result):
        self.busy = False
        if mode == self.mode and result and self.active:
            self.history = self.history[-4:] + [result]
            self.index = len(self.history) - 1
            self.display()
        step, self.pending_step = self.pending_step, None
        if step and mode == self.mode and self.active:
            self.advance(step)
        return False

    def display(self):
        image = (
            self.images[1]
            if self.slides.get_visible_child() == self.images[0]
            else self.images[0]
        )
        data, caption, _ = self.history[self.index]
        self.refresh_info()
        image.set_paintable(Gdk.Texture.new_from_bytes(GLib.Bytes.new(data)))
        self.slide_count += 1
        image.moving = image.animate = self.options["motion"] and (
            image.texture.get_width() >= 2.2*image.texture.get_height() or self.slide_count%3 == 0)
        self.slides.set_visible_child(image)
        print("Immich preview displayed", flush=True)

    def target(self):
        if (
            not self.active
            or self.busy
            or not self.history
            or self.slides.get_transition_running()
        ):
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
