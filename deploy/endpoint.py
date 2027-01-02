#!/usr/bin/python3
"""GNOME pilot. Remote access is restricted to an authenticated SSH tunnel."""
import asyncio
import time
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
import recent
import controllers
import re
from urllib.parse import urlsplit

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
if "Games" in sites:
    actions.insert(5,"Games")
if "Lingopie" in sites:
    actions.insert(6,"Lingopie")
if "Nebula" in sites:
    actions.insert(7,"Nebula")
for extra in ("Music","Prime","AmazonMusic"):
    if extra in sites:
        actions.insert(actions.index("Home"),extra)
columns = 3 if len(actions)>=9 else 2
game_room = None
invite_window = None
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
    global player,game_room,suspended,paused_media,saved_app,music_mode
    music_mode=False
    suspended=paused_media=saved_app=False
    if game_room:
        game_room = None
        dismiss_invite()
        for slot in range(4):
            controllers.emit(slot,None)
    if player:
        subprocess.run(["systemctl", "--user", "stop", "sofahelm-player.service"],
                       timeout=10, stderr=subprocess.DEVNULL)
        player = False
        (runtime/"sofahelm-amazon"/"amazon.js").unlink(missing_ok=True)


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


card_cache = []
cache_time = 0.0


def browser_cards(window):
    """Skip whole offscreen shelves, including their hidden preview controls."""
    import time
    global card_cache, cache_time
    jelly = current_app == "Jellyfin"
    if card_cache and time.monotonic() - cache_time < 20:
        try:
            updated = []
            for obj, *_ in card_cache:
                box = obj.get_extents(Atspi.CoordType.WINDOW)
                if box.width > 0:
                    updated.append((obj, box.x + box.width/2, box.y,
                                    obj.get_state_set().contains(Atspi.StateType.FOCUSED), box.height))
            if any(c[3] for c in updated):
                cache_time = time.monotonic()
                return updated
        except GLib.Error:
            pass
    cards = []
    scanned = 0
    def visit(node, page=False):
        nonlocal scanned
        if not node or scanned >= 1400:
            return
        scanned += 1
        role = node.get_role_name()
        if role == "document web":
            if not node.get_state_set().contains(Atspi.StateType.SHOWING):
                return
            page = True
        if page:
            if jelly and role in ("image","link","button") and "cardImageContainer" in node.get_attributes().get("class", ""):
                box = node.get_extents(Atspi.CoordType.WINDOW)
                if (box.width > 100 and box.height > 90 and -500 < box.x < 2500
                        and -650 < box.y < 1650 and "cardImageContainer" in node.get_attributes().get("class", "")):
                    cards.append((node, box.x + box.width/2, box.y,
                                  node.get_state_set().contains(Atspi.StateType.FOCUSED), box.height))
                return
            if jelly and role == "button" and node.get_state_set().contains(Atspi.StateType.FOCUSED):
                if "detailButton" in node.get_attributes().get("class", "").split():
                    cards.clear()
                    scanned = 1400
                    return
            if role in ("button", "image", "paragraph", "heading", "text", "static"):
                return
            if not jelly and role == "entry" and node.get_state_set().contains(Atspi.StateType.FOCUSED):
                cards.clear()
                scanned = 1400
                return
            if role in ("section", "link"):
                box = node.get_extents(Atspi.CoordType.WINDOW)
                if role == "link":
                    if not jelly and 140 <= box.width < 1450 and 100 <= box.height < 900 and -600 < box.x < 2600:
                        cards.append((node, box.x + box.width/2, box.y,
                                      node.get_state_set().contains(Atspi.StateType.FOCUSED), box.height))
                    return
                if box.height > 0 and box.width > 0 and (box.y + box.height < -250 or box.y > 1550 or
                                   box.x > 2600 or box.x + box.width < -250):
                    return
        for child in node:
            if scanned >= 1400:
                return
            visit(child, page)
    visit(window)
    card_cache = cards
    cache_time = time.monotonic()
    return cards


netflix_row = []


def navigate(frame, key):
    """Choose a visible target in the requested direction within the active page."""
    if key not in ("Left", "Right", "Up", "Down"):
        return False
    if current_app in ("Viki", "Jellyfin"):
        grid = browser_cards(frame)
        if grid:
            if not any(c[3] for c in grid):
                grid = [c for c in grid if 0 < c[1] < 1920 and 0 <= c[2] < 1550]
            dest = watch_target(grid, key, 1550)
            if dest and dest[3] and key in ("Right", "Down", "Left") and card_cache:
                # A scroll can reveal cards outside the cached viewport.
                card_cache.clear()
                grid = browser_cards(frame)
                dest = watch_target(grid, key, 1550)
            if dest:
                obj, _, top, focused, h = dest
                if not focused:
                    obj.grab_focus()
                if top < 84 or top+h > 1080:
                    obj.scroll_to(Atspi.ScrollType.ANYWHERE)
                return True
    state = Atspi.StateType
    if netflix and netflix_row and key in ("Left", "Right"):
        row, index, deadline = netflix_row
        dest = index + (1 if key == "Right" else -1)
        if time.monotonic() < deadline and 0 <= dest < len(row):
            try:
                if row[index].get_state_set().contains(state.FOCUSED) and row[dest].grab_focus():
                    netflix_row[1] = dest
                    return True
            except GLib.Error:
                pass
    netflix_row.clear()
    targets = []
    scanned = 0
    tiles = []
    cards = []
    header_links = []
    limit = 5000 if watch else 620

    def walk(node, page=False, row=False):
        nonlocal scanned, width, height
        if node is None or scanned >= limit:
            return
        scanned += 1
        role = node.get_role_name()
        if role == "document web":
            if not node.get_state_set().contains(state.SHOWING):
                return
            page = True
            # Scaled Chromium reports the frame in logical units and links
            # in document pixels. Measure in the links' coordinate space.
            if watch:
                viewport = node.get_extents(Atspi.CoordType.WINDOW)
                if viewport.width > 0 and viewport.height > 0:
                    width, height = viewport.width, viewport.height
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
                    target = min(peers, key=lambda v: abs(v[1]-x))[0]
                    if netflix:
                        row = [v[0] for v in sorted(tiles, key=lambda v:v[1]) if abs(v[2]-y)<30]
                        netflix_row[:] = [row, row.index(target), time.monotonic()+4]
                    return target.grab_focus()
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


kids_grid = None
kids_buttons = []


def show_kids(items):
    global kids_grid
    stop_player()
    frame.active = False
    if kids_grid:
        stack.remove(kids_grid)
    kids_buttons.clear()
    kids_grid = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=24,
                        halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
    title = Gtk.Label()
    title.set_markup('<span size="42000" weight="bold">What shall we watch?</span>')
    kids_grid.append(title)
    grid = Gtk.Grid(column_spacing=22, row_spacing=22, column_homogeneous=True)
    for idx,item in enumerate(items[:12]):
        label = Gtk.Label(label=item["title"],wrap=True,justify=Gtk.Justification.CENTER)
        label.set_max_width_chars(17)
        info = Gtk.Label(label=item["app"]+"   ·   "+item["rating"])
        info.add_css_class("kid-source")
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=12,valign=Gtk.Align.CENTER)
        box.append(label)
        box.append(info)
        button = Gtk.Button(child=box)
        button.set_size_request(375,182)
        button.add_css_class("kid-card")
        button.add_css_class("tile-"+item["app"])
        button.connect("clicked",lambda _,v=item:dispatch(v["app"], route=v["route"]))
        kids_buttons.append((button,item))
        grid.attach(button,idx%4,idx//4,1,1)
    kids_grid.append(grid)
    kids_grid.append(Gtk.Label(label="Use the arrows to explore   ·   Select a show   ·   Press Play"))
    stack.add_child(kids_grid)
    stack.set_visible_child(kids_grid)
    window.present()
    kids_buttons[0][0].grab_focus()
    return True


def kids_key(key, member=None):
    if not kids_grid or stack.get_visible_child()!=kids_grid or player:
        return False
    index = next((i for i,(b,_) in enumerate(kids_buttons) if b.has_focus()),0)
    if key=="Select":
        item=kids_buttons[index][1]
        dispatch(item["app"],route=item["route"],member=member if item["app"]=="Jellyfin" else None)
        return True
    step={"Left":-1,"Right":1,"Up":-4,"Down":4}.get(key)
    if step is None:
        return False
    dest=index+step
    if 0<=dest<len(kids_buttons) and (abs(step)==4 or index//4==dest//4):
        kids_buttons[dest][0].grab_focus()
    return True


def show_home(frame_on):
    window.unminimize()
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
        frame.toggle_pause()
        frame.tick()
    else:
        show_home(False)
    return True


def active_browser(background=False):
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

    return next((w for app in Atspi.get_desktop(0) if owns(app.get_process_id())
                  for w in app if w.get_state_set().contains(Atspi.StateType.ACTIVE) or (background and w.get_role_name()=="frame")), None)


def jelly_play(window, check_only=False, focus=False):
    """Activate the primary details action only when no other control owns focus."""
    for doc in recent.descendants(window, [260]):
        if doc.get_role_name() != "document web" or not doc.get_state_set().contains(Atspi.StateType.SHOWING):
            continue
        attrs = doc.get_document_attributes()
        if urlsplit(attrs.get("DocURL") or attrs.get("URI", ""))[:2] != urlsplit(sites["Jellyfin"])[:2]:
            continue
        primary = None
        for node in recent.descendants(doc, [290]):
            role = node.get_role_name()
            if role in ("dialog", "alert dialog") and node.get_state_set().contains(Atspi.StateType.SHOWING):
                return False
            if role in ("button", "entry", "link", "image"):
                flags = node.get_state_set()
                classes = node.get_attributes().get("class", "").split()
                if role == "button" and "btnPlay" in classes and "detailButton" in classes and flags.contains(Atspi.StateType.SHOWING):
                    primary = node
                elif flags.contains(Atspi.StateType.FOCUSED):
                    return False
        if primary and focus:
            return primary.grab_focus()
        return bool(primary and (check_only or primary.do_action(0)))
    return False


def focus_details(generation, attempts=10):
    if not player or generation != command_number or current_app not in ("Jellyfin", "Viki"):
        return False
    try:
        browser = active_browser()
        if browser and (jelly_play(browser, focus=True) if current_app == "Jellyfin" else viki_play(browser, False, focus=True)):
            return False
    except GLib.Error:
        pass
    if attempts > 1:
        GLib.timeout_add(300, focus_details, generation, attempts-1)
    return False


def viki_play(window, select, focus=False):
    for doc in recent.descendants(window, [300]):
        if doc.get_role_name() != "document web" or not doc.get_state_set().contains(Atspi.StateType.SHOWING):
            continue
        attrs = doc.get_document_attributes()
        url = urlsplit(attrs.get("DocURL") or attrs.get("URI", ""))
        if url.scheme != "https" or url.hostname not in ("www.viki.com", "viki.com"):
            continue
        if focus and "/videos/" in url.path:
            return False
        primary = None
        for node in recent.descendants(doc, [550]):
            role = node.get_role_name()
            if role == "dialog" and node.get_state_set().contains(Atspi.StateType.SHOWING):
                return False
            if role not in ("button", "entry", "link"):
                continue
            focused = node.get_state_set().contains(Atspi.StateType.FOCUSED)
            if focused and role == "entry":
                return False
            if focus and focused:
                return False
            if focused and role == "link":
                link = node.get_hyperlink()
                if select or (link and "/videos/" in link.get_uri(0)):
                    return node.do_action(0)
            if role != "button":
                continue
            label = (node.get_name() or "").strip().casefold()
            if focused and select:
                return node.do_action(0)
            if any(word in label for word in ("trailer", "preview", "watchlist", "playlist")):
                continue
            if label.startswith(("play", "resume", "continue watching", "watch now", "watch episode", "pause")):
                rect = node.get_extents(Atspi.CoordType.WINDOW)
                if rect.width > 150 and rect.height > 30:
                    primary = node
                elif not focus and "/videos/" in url.path and label in ("play", "pause"):
                    return node.do_action(0)
        if primary:
            if focus:
                return primary.grab_focus()
            primary.scroll_to(Atspi.ScrollType.ANYWHERE)
            return primary.do_action(0)
    return False


def watch_select(window, select):
    """Prefer the focused grid link or the visible Video.js play control."""
    in_player = False
    for node in recent.descendants(window, [600]):
        role = node.get_role_name()
        if role in ("entry", "link", "button") and node.get_state_set().contains(Atspi.StateType.FOCUSED):
            if role == "link":
                return select and node.do_action(0)
            if not in_player:
                return False
        if role == "landmark" and "video-js" in node.get_attributes().get("class", "").split():
            in_player = True
        if in_player and role == "button":
            classes = node.get_attributes().get("class", "").split()
            if ("vjs-big-play-button" in classes or "vjs-play-control" in classes) and node.get_state_set().contains(Atspi.StateType.SHOWING):
                return node.do_action(0)
    return False


def lingopie_click(browser, generation):
    for doc in recent.descendants(browser,[160]):
        if doc.get_role_name()!="document web":
            continue
        url=urlsplit(doc.get_document_attributes().get("URI",""))
        if url.hostname!="lingopie.com" or not url.path.startswith("/app/catalog/"):
            continue
        for node in recent.descendants(doc,[1800]):
            if not node.get_state_set().contains(Atspi.StateType.FOCUSED):
                continue
            if not set(node.get_attributes().get("class","").split()).intersection({"movie","content"}):
                return False
            box=node.get_extents(Atspi.CoordType.WINDOW)
            x,y=box.x+box.width//2,box.y+box.height//2
            if not (0<x<window.get_width() and 0<y<window.get_height()):
                return False
            def move(dx,dy):
                if generation==command_number and browser.get_state_set().contains(Atspi.StateType.ACTIVE):
                    send_input("Move",json.dumps([dx,dy]))
                return False
            def click():
                try:
                    if generation!=command_number or not browser.get_state_set().contains(Atspi.StateType.ACTIVE):
                        return False
                    if not node.get_state_set().contains(Atspi.StateType.FOCUSED):
                        return False
                    rect=node.get_extents(Atspi.CoordType.WINDOW)
                    if not (rect.x<=x<rect.x+rect.width and rect.y<=y<rect.y+rect.height):
                        return False
                    send_input("Click")
                except GLib.Error:
                    pass
                return False
            move(-4200,-4200)
            GLib.timeout_add(100,move,x,0)
            GLib.timeout_add(200,move,0,y)
            GLib.timeout_add(600,click)
            return True
    return False


def netflix_blocked(browser):
    if not browser:
        return False
    for doc in recent.descendants(browser,[200]):
        if doc.get_role_name()!="document web":
            continue
        attrs=doc.get_document_attributes()
        url=urlsplit(attrs.get("DocURL") or attrs.get("URI",""))
        if url.hostname!="www.netflix.com" or not url.path.startswith("/watch/"):
            continue
        for node in recent.descendants(doc,[400]):
            if "watch-video--autoplay-blocked" not in node.get_attributes().get("class","").split():
                continue
            for b in recent.descendants(node,[140]):
                if b.get_role_name()=="button" and b.get_name()=="Play" and b.get_state_set().contains(Atspi.StateType.SHOWING):
                    return b.do_action(0)
    return False


def music_ready(generation, finish, attempts=20):
    if generation!=launch_generation or not player or suspended:
        finish(False)
        return False
    try:
        browser=active_browser()
        if browser:
            for doc in recent.descendants(browser,[230]):
                if doc.get_role_name()!="document web" or not doc.get_state_set().contains(Atspi.StateType.SHOWING):
                    continue
                attrs=doc.get_document_attributes()
                url=urlsplit(attrs.get("URI") or attrs.get("DocURL",""))
                if url[:2]==urlsplit(sites["Jellyfin"])[:2] and url.fragment.startswith("/music"):
                    finish(True)
                    return False
    except (GLib.Error,OSError,subprocess.TimeoutExpired):
        pass
    if attempts>1:
        GLib.timeout_add(550,music_ready,generation,finish,attempts-1)
    else:
        finish(False)
    return False


music_mode = False


def music_button(classes):
    if not player or current_app!="Jellyfin":
        return False
    browser=active_browser(background=music_mode)
    for doc in recent.descendants(browser,[220]):
        if doc.get_role_name()!="document web":
            continue
        uri=doc.get_document_attributes().get("URI","")
        if urlsplit(uri)[:2]!=urlsplit(sites["Jellyfin"])[:2]:
            continue
        for node in recent.descendants(doc,[2200]):
            if node.get_role_name() not in ("button","push button"):
                continue
            if classes.intersection(node.get_attributes().get("class","").split()) and node.get_state_set().contains(Atspi.StateType.SHOWING):
                return node.do_action(0)
    return False


def music_frame():
    global suspended,paused_media
    if not player or not music_mode or current_app!="Jellyfin":
        return False
    if not suspended:
        suspended=True
        paused_media=False
        show_home(True)
        window.present()
        GLib.timeout_add(700,ensure_frame)
    return True


def album_ready(generation,finish,photos,attempts=17):
    if not player or launch_generation!=generation:
        finish(False)
        return False
    try:
        if music_button({"btnPlay","btnPlayAll"}):
            if photos:
                GLib.timeout_add(1000,lambda: (music_frame(),False)[1] if launch_generation==generation else False)
            finish(True)
            return False
    except (GLib.Error,OSError):
        pass
    if attempts>1:
        GLib.timeout_add(650,album_ready,generation,finish,photos,attempts-1)
    else:
        finish(False)
    return False


def music_shuffle():
    if not player or suspended or current_app!="Jellyfin":
        return False
    browser=active_browser()
    for doc in recent.descendants(browser,[230]):
        if doc.get_role_name()!="document web":
            continue
        attrs=doc.get_document_attributes()
        uri=attrs.get("DocURL") or attrs.get("URI","")
        if urlsplit(uri)[:2]!=urlsplit(sites["Jellyfin"])[:2]:
            continue
        for node in recent.descendants(doc,[900]):
            if node.get_role_name() not in ("button","push button"):
                continue
            if "btnShuffle" in node.get_attributes().get("class","").split() and node.get_state_set().contains(Atspi.StateType.SHOWING):
                return node.do_action(0)
    return False


def channel_play(generation,route,remaining=14):
    if generation!=launch_generation or suspended or not player:
        return False
    try:
        browser=active_browser()
        if current_app=="Netflix" and netflix_blocked(browser):
            return False
        if browser and current_app=="Jellyfin":
            for doc in recent.descendants(browser,[200]):
                if doc.get_role_name()!="document web":
                    continue
                uri=doc.get_document_attributes().get("URI","")
                if uri.endswith(route) and jelly_play(browser):
                    return False
    except GLib.Error:
        pass
    if remaining>1:
        GLib.timeout_add(650,channel_play,generation,route,remaining-1)
    return False


def press(name, text):
    global profile_mode, command_number
    if name != "Move":
        command_number += 1
    if suspended and not window.is_active():return False
    if window.is_active() or not player:
        if not window.is_active():
            return False
        if frame.active:
            return frame_key(name)
        if kids_grid and stack.get_visible_child()==kids_grid:
            return kids_key(name)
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

    browser_window = active_browser()
    if browser_window is None:
        return False
    if current_app=="AmazonMusic" and name in ("Next","Previous","PlayPause"):
        return send_input({"Next":"MediaNext","Previous":"MediaPrev","PlayPause":"MediaToggle"}[name])
    if name in ("SeekBack", "SeekForward"):
        if not netflix:
            return False
        for doc in recent.descendants(browser_window, [300]):
            if doc.get_role_name() == "document web" and doc.get_state_set().contains(Atspi.StateType.SHOWING):
                attrs = doc.get_document_attributes()
                url = urlsplit(attrs.get("DocURL") or attrs.get("URI", ""))
                if url.hostname == "www.netflix.com" and url.path.startswith("/watch/"):
                    return send_input("Left" if name == "SeekBack" else "Right")
        return False
    if name in ("Select", "Click", "Back", "Escape"):
        card_cache.clear()
    if name in ("Select", "PlayPause"):
        if current_app=="Netflix" and netflix_blocked(browser_window):
            return True
        if current_app == "Jellyfin" and jelly_play(browser_window):
            return True
        if current_app == "Viki" and viki_play(browser_window, name == "Select"):
            if name == "Select":
                GLib.timeout_add(450, focus_details, command_number)
            return True
        if watch and watch_select(browser_window, name == "Select"):
            return True
        if name == "PlayPause" and current_app in ("Viki", "Jellyfin", "Watch"):
            # A media key cannot page down an unfocused web document.
            return send_input("MediaToggle")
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
    if current_app=="Lingopie" and name in ("Select","PlayPause"):
        if lingopie_click(browser_window,command_number):
            return True
        if name=="PlayPause":
            return send_input("MediaToggle")
    if current_app in ("Prime","Lingopie","Nebula") and name in ("Left","Right","Up","Down","Select"):
        return send_input(name, text)
    if navigate(browser_window, name):
        return True
    if profile_mode and name in ("Left", "Right"):
        name = "Previous" if name == "Left" else "Next"
    if name in ("Select", "Click"):
        profile_mode = False
        if current_app in ("Viki", "Jellyfin"):
            GLib.timeout_add(350, focus_details, command_number)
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
        if name in ("Mute", "VolumeDown", "VolumeUp", "MediaToggle","MediaNext","MediaPrev"):
            # Route through GNOME so the shell owns the fullscreen volume OSD.
            code = {"Mute": 113, "VolumeDown": 114, "VolumeUp": 115, "MediaToggle": 164,"MediaNext":163,"MediaPrev":165}[name]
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


current_app = ""
current_origin = ""
last_media = None
search_choices = {}


expanded_nebula = None


def nebula_fullscreen(browser, route):
    """Nebula labels its toggle identically in both states. Inspect video bounds first."""
    if not browser or not route.startswith("/videos/"):
        return False
    for doc in recent.descendants(browser,[240]):
        if doc.get_role_name()!="document web" or not doc.get_state_set().contains(Atspi.StateType.SHOWING):
            continue
        attrs=doc.get_document_attributes()
        url=urlsplit(attrs.get("DocURL") or attrs.get("URI",""))
        if url[:2]!=("https","nebula.tv") or url.path!=route:
            continue
        page=doc.get_extents(Atspi.CoordType.WINDOW)
        video=None
        for node in recent.descendants(doc,[550]):
            role=node.get_role_name()
            if role=="video":
                box=node.get_extents(Atspi.CoordType.WINDOW)
                if box.width<page.width*.35 or box.height<160:
                    continue
                if box.width>=page.width*.97 and box.height>=page.height*.97:
                    return True
                video=box
            elif video and role=="button" and node.get_name()=="Full screen" and node.get_state_set().contains(Atspi.StateType.SHOWING):
                button=node.get_extents(Atspi.CoordType.WINDOW)
                if video.x<=button.x<=video.x+video.width and video.y<=button.y<=video.y+video.height+80:
                    return node.do_action(0)
        break
    return False


subtitle_language = ""
subtitle_attempt = None


def viki_document():
    if current_app != "Viki" or suspended or not player:
        return
    for node in recent.descendants(active_browser(), [350]):
        if node.get_role_name() != "document web" or not node.get_state_set().contains(Atspi.StateType.SHOWING):
            continue
        url = urlsplit(node.get_document_attributes().get("DocURL", ""))
        if url.scheme == "https" and url.hostname == "www.viki.com" and url.path.startswith("/videos/"):
            return node, url.path


def subtitles(language, finish=None):
    global subtitle_attempt
    page = viki_document()
    if not page or language not in ("es", "en"):
        if finish:
            finish(False)
        return
    doc, path = page
    token = (launch_generation, path, language)
    if not finish and subtitle_attempt == token:
        return
    subtitle_attempt = token
    label = "Español" if language == "es" else "English"

    def step(stage):
        try:
            live = viki_document()
            if not live or live[1] != path or subtitle_attempt != token:
                return False
            if stage == 0:
                button = next((n for n in recent.descendants(live[0], [450])
                               if n.get_role_name()=="button" and n.get_name()=="Select subtitles"), None)
                if not button:
                    return False
                rect = button.get_extents(Atspi.CoordType.WINDOW)
                view = live[0].get_extents(Atspi.CoordType.WINDOW)
                dx = rect.x + rect.width//2 - view.x - view.width
                dy = rect.y + rect.height//2 - view.y - view.height
                send_input("Move", json.dumps([dx, dy]))
                GLib.timeout_add(480, choose, 1)
                return None
            nodes = list(recent.descendants(live[0], [450]))
            if not any(n.get_role_name()=="button" and n.get_name()=="Subtitle Appearance" for n in nodes):
                return False
            for n in nodes:
                if n.get_role_name()=="list item" and (n.get_name() or "").split()[:1]==[label]:
                    if any(c.get_role_name()=="image" for c in n):
                        return True
                    return bool(n.do_action(0))
        except GLib.Error:
            pass
        return False

    def choose(stage):
        ok = step(stage)
        if ok is None:
            return False
        if subtitle_attempt == token:
            send_input("Move", "[-360,-180]")
        if finish:
            finish(bool(ok))
        return False

    send_input("Move", "[8000,8000]")
    GLib.timeout_add(180, choose, 0)


def monitor():
    global last_media, expanded_nebula
    if player and current_app in ("Netflix", "Viki", "Watch", "Nebula", "Lingopie", "Prime"):
        try:
            if current_app == "Viki":
                recent.dismiss_viki_notice(active_browser())
            media = recent.playing(current_app, current_origin, active_browser)
            if media and current_app=="Nebula" and not suspended:
                target=(launch_generation,media[1])
                if target!=expanded_nebula and nebula_fullscreen(active_browser(),media[1]):
                    expanded_nebula=target
            if current_app=="Viki" and subtitle_language and not suspended and (media or last_media):
                subtitles(subtitle_language)
            if media and media != last_media:
                recent.remember(current_app, *media)
                last_media = media
        except (GLib.Error, OSError, ValueError):
            pass
    return True


def jelly_poll(generation, attempts, search=False, resume="", finish=None):
    if generation != command_number or not player:
        if finish:
            finish(False)
        return False
    try:
        cards = recent.jelly_cards(active_browser(), sites["Jellyfin"], search)
        if cards:
            if search:
                search_choices.clear()
                for title, _, link in cards:
                    search_choices[secrets.token_hex(12)] = (title, link)
                finish({"items": [dict(app="Jellyfin", title=v[0], id=k) for k,v in search_choices.items()]})
            elif resume:
                play = next((p for t,p,_ in cards if t == resume), None)
                if play:
                    started = bool(play.do_action(0))
                    if started:
                        recent.remember("Jellyfin", resume)
                    finish(started)
                elif attempts > 1:
                    GLib.timeout_add(600, jelly_poll, generation, attempts-1, search, resume, finish)
                else:
                    finish(False)
            else:
                known = {i["title"] for i in recent.items if i["app"] == "Jellyfin"}
                for title, _, _ in reversed(cards):
                    if title not in known:
                        recent.remember("Jellyfin", title)
                if finish:
                    finish(recent.listing())
            return False
    except (GLib.Error, OSError, ValueError):
        pass
    if attempts > 1:
        GLib.timeout_add(600, jelly_poll, generation, attempts-1, search, resume, finish)
    elif finish:
        finish(False if resume else {"items": [], "empty": True})
    return False


agent_link = None
requested_routes = {}


def start_sso(generation, remaining=12):
    """Use the site's own provider button only on its login screen, once per launch."""
    if not player or generation != launch_generation or suspended:
        return False
    try:
        browser = active_browser()
        if browser:
            for doc in recent.descendants(browser, [160]):
                if doc.get_role_name() != "document web" or not doc.get_state_set().contains(Atspi.StateType.SHOWING):
                    continue
                attrs = doc.get_document_attributes()
                url = urlsplit(attrs.get("DocURL") or attrs.get("URI", ""))
                if url.scheme != "https" or url[:2] != urlsplit(sites[current_app])[:2]:
                    continue
                if current_app=="Nebula":
                    if url.path=="/login":
                        for link in recent.descendants(doc,[450]):
                            if link.get_role_name()=="link" and link.get_name()=="Scan a code":
                                link.do_action(0)
                                return False
                    continue
                login = {"Games":"/login", "Photos":"/auth/login", "Jellyfin":"/web"}
                if url.path.rstrip("/") != login[current_app]:
                    continue
                for node in recent.descendants(doc, [130]):
                    if node.get_role_name() not in ("button","push button","link"):
                        continue
                    if (node.get_name() or "").strip().lower() not in ("sign in with zitadel","login with zitadel"):
                        continue
                    if node.get_state_set().contains(Atspi.StateType.SHOWING) and node.do_action(0):
                        return False
    except (GLib.Error, OSError, KeyError):
        pass
    if remaining > 1:
        GLib.timeout_add(750, start_sso, generation, remaining-1)
    return False


def amazon_extension(email):
    import time
    root=runtime/"sofahelm-amazon"
    root.mkdir(mode=0o700,exist_ok=True)
    source=pathlib.Path(__file__).with_name("prime")
    for asset in ("manifest.json","navigation.js","focus.css","music.js"):
        shutil.copyfile(source/asset,root/asset)
    options=json.dumps(dict(email=email,expires=int(time.time()+90)*1000))
    (root/"amazon.js").write_text("const {email,expires}="+options+";\n"+(source/"amazon.js").read_text())
    return "--load-extension="+str(root)


def login_extension(member):
    import time
    root = runtime / "sofahelm-login"
    root.mkdir(mode=0o700, exist_ok=True)
    issuer = member["issuer"].rstrip("/")
    if not re.fullmatch(r"https://[A-Za-z0-9.-]+",issuer):
        raise ValueError("Invalid issuer")
    options = dict(issuer=issuer,account=member["login"],expires=int(time.time()+45)*1000)
    script = "const {issuer,account,expires}="+json.dumps(options)+";\n"
    script += pathlib.Path(__file__).with_name("signin.js").read_text()
    (root/"login.js").write_text(script)
    scripts = [dict(matches=[issuer+"/ui/v2/*"],js=["login.js"])]
    if current_app=="Games":
        origin = urlsplit(sites["Games"])
        (root/"romm.js").write_text(pathlib.Path(__file__).with_name("romm.js").read_text())
        scripts.append(dict(matches=["https://"+origin.netloc+"/*"],js=["romm.js"]))
    (root/"manifest.json").write_text(json.dumps(dict(manifest_version=3,
        name="SofaHelm sign-in",version="1.0",content_scripts=scripts)))
    return "--load-extension="+str(root)


launch_generation = 0


def dispatch(name, text="", route="", finish=None, resume="", approved=False, member=None, from_launcher=False, hint=None):
    global current_app, current_origin, last_media, game_room, saved_app, music_mode, subtitle_language
    if name in ("Viki","Search"):
        subtitle_language = (member or {}).get("subtitles","")
        member = None
    card_cache.clear()
    netflix_row.clear()
    global player, profile_mode, netflix, command_number, watch
    command_number += 1
    if (name in ("Games","Photos","Watch","Lingopie","Nebula","Prime","AmazonMusic","Music") or (name=="Jellyfin" and from_launcher)) and not approved and not member:
        requested_routes[name]=route
        if agent_link:
            loop,ws=agent_link
            asyncio.run_coroutine_threadsafe(ws.send_json({"unlock":name}),loop)
            caption.set_text("Approve on your enrolled phone")
        return False
    if name in ("Home", "Frame", "Launcher", "Sequence", "Shuffle", "Moments"):
        if music_mode and name in ("Frame","Sequence","Shuffle","Moments"):
            music_frame()
        else:
            stop_player()
        if name in ("Sequence", "Shuffle", "Moments"):
            frame.mode = name
            frame.history.clear()
            frame.index = -1
        show_home(name != "Launcher")
        window.present()
    elif name in ("Prime", "AmazonMusic", "Music", "Nebula", "Lingopie", "Games", "Netflix", "Viki", "Jellyfin", "Photos", "Watch", "SwitchAmazonMusic", "SwitchPrime", "SwitchMusic", "SwitchNebula", "SwitchJellyfin", "SwitchWatch", "SwitchGames", "SwitchLingopie", "SwitchPhotos", "Search", "NetflixSearch", "JellyfinSearch"):
        global launch_generation
        launch_generation += 1
        name = name.removeprefix("Switch")
        url = {"Netflix": "https://www.netflix.com/browse", "Viki": "https://www.viki.com/", **sites}.get(name)
        if name=="Nebula" and not route and urlsplit(url).hostname=="nebula.tv":
            url="https://nebula.tv/login/scan"
        is_music=name=="Music"
        if is_music:name="Jellyfin"
        search_choices.clear()
        current_app = {"Search":"Viki", "NetflixSearch":"Netflix", "JellyfinSearch":"Jellyfin"}.get(name, name)
        last_media = None
        if route:
            origin = urlsplit(url)
            url = origin.scheme + "://" + origin.netloc + route
        if name == "JellyfinSearch":
            text = re.sub(r"(?i)\bman\s+kind\b", "mankind", text)
            url = sites["Jellyfin"].rstrip("/") + "/web/#/search.html?" + urlencode({"query": text}, quote_via=quote)
        if name == "NetflixSearch":
            url = "https://www.netflix.com/search?" + urlencode({"q": text})
        if name == "Search":
            url = "https://www.viki.com/search?" + urlencode({"q": text})
        current_origin = url
        stop_player()
        music_mode=is_music
        frame.active = False
        watch = name == "Watch"
        netflix = profile_mode = name in ("Netflix", "NetflixSearch")
        properties = []
        browser = ["/usr/bin/firefox", "--no-remote", "--kiosk", url]
        if name in ("Watch", "Photos", "Games", "Lingopie", "Nebula", "Prime", "AmazonMusic", "Jellyfin", "JellyfinSearch"):
            profile = runtime / "sofahelm-private"
            properties = ["--property=RuntimeDirectory=sofahelm-private",
                          "--property=RuntimeDirectoryMode=0700"]
            extensions=[]
            hint = hint or member or {}
            if name in ("Prime","AmazonMusic"):
                extensions=[amazon_extension(hint.get("amazon",""))]
            elif name in ("Lingopie","Nebula"):
                extensions=["--load-extension=/usr/local/lib/sofahelm/"+name.lower()]
            elif hint.get("login") and name!="Nebula":
                extensions=[login_extension(hint)]
            if approved or member:
                # Reuse the existing owner Games profile as the shared SSO cookie store.
                profile=pathlib.Path.home()/".local/state/sofahelm/profiles"/("Amazon" if name in ("Prime","AmazonMusic") else name if name in ("Lingopie","Nebula") else "Games")
                profile.mkdir(mode=0o700, parents=True,exist_ok=True)
                properties=[]
            browser = [shutil.which("chromium-browser") or "/usr/bin/chromium",
                       "--user-data-dir=" + str(profile), "--no-first-run",
                       *extensions, *([] if approved or member or hint or name in ("Lingopie","Nebula","Prime","AmazonMusic") else ["--incognito"]), "--password-store=basic", "--disable-sync",
                       "--disable-notifications", "--no-default-browser-check",
                       "--force-renderer-accessibility", "--force-device-scale-factor=1.5",
                       "--ozone-platform=wayland", "--kiosk", url]
        subprocess.run(["systemd-run", "--user", "--quiet", "--collect",
                        "--unit=sofahelm-player", "--service-type=exec",
                        "--property=BindsTo=sofahelm.service", "--property=After=sofahelm.service", "--property=ExitType=cgroup",
                        "--description=SofaHelm browser", "--property=KillMode=mixed", "--property=TimeoutStopSec=8", "--property=StandardOutput=null",
                        "--property=StandardError=null", *properties, *browser], check=True, timeout=4)
        player = True
        saved_app=bool(approved or member)
        if current_app in ("Photos","Games","Jellyfin","Nebula"):
            GLib.timeout_add(1000, start_sso, launch_generation)
        if name == "Games":
            game_room = secrets.token_hex(12)
        if name in ("Jellyfin", "JellyfinSearch") and not route:
            GLib.timeout_add(1500, jelly_poll, command_number, 15, name == "JellyfinSearch", resume, finish)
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


suspended = paused_media = saved_app = absent = False


def ensure_frame():
    if suspended and not window.is_active() and active_browser():
        KEYS["ShowFrame"]=(Gdk.KEY_Alt_L,Gdk.KEY_Tab)
        send_input("ShowFrame")
    return False


def recovery_check():
    global suspended, paused_media
    if absent and not player and kids_grid and stack.get_visible_child()==kids_grid:
        show_home(True)
    if absent and player and not suspended and not window.is_active():
        if music_mode:
            music_frame()
            return True
        try:
            paused_media=recent.timeline(current_app,current_origin,"HoldPlayback")
        except (GLib.Error,OSError,ValueError):
            paused_media=False
        suspended=True
        dismiss_invite()
        show_home(True)
        window.present()
        GLib.timeout_add(700,ensure_frame)
    return True


def return_to_app():
    global suspended,paused_media
    if not suspended or not player:return False
    suspended=False
    frame.active=False
    window.set_visible(False)
    if paused_media:
        try:
            recent.timeline(current_app,current_origin,"ResumePlayback",paused_media)
        except (GLib.Error,OSError,ValueError):
            pass
        paused_media=False
    return {"opened":"Music" if music_mode else current_app}


def set_absent(value):
    global absent
    absent = value
    frame.unpaired=value
    frame.refresh_info()
    recovery_check()
    return False


def dismiss_invite(expected=None):
    global invite_window
    if invite_window and (expected is None or expected is invite_window):
        invite_window.destroy()
        invite_window=None
    return False


def show_invite(code):
    global invite_window
    dismiss_invite()
    invite_window=Gtk.Window(application=window.get_application(),decorated=False,title="Join game",resizable=False)
    box=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=12,margin_top=25,margin_bottom=25,margin_start=34,margin_end=34)
    box.append(Gtk.Label(label="Scan to join the game"))
    box.append(Gtk.Image(paintable=code_texture(code),pixel_size=532))
    box.append(Gtk.Label(label="One player  ·  90 seconds"))
    invite_window.set_child(box)
    invite_window.present()
    GLib.timeout_add_seconds(90,dismiss_invite,invite_window)


def code_texture(code):
    raw = subprocess.check_output(["qrencode", "-s", "7", "-o", "-"],
                                  input=(sites["Hub"] + "/#" + code).encode())
    loader = GdkPixbuf.PixbufLoader.new_with_type("png")
    loader.write(raw)
    loader.close()
    texture = Gdk.Texture.new_for_pixbuf(loader.get_pixbuf())
    return texture


def show_code(code):
    if not code:
        frame.qr.clear()
        picture.clear()
        caption.set_text("Connecting to room controller…")
        return False
    texture = code_texture(code)
    picture.set_from_paintable(texture)
    frame.qr.set_from_paintable(texture)
    frame.refresh_info()
    caption.set_text("Scan to control this TV or search by phone")
    return False


async def run_agent():
    global agent_link
    credential = pathlib.Path("/etc/sofahelm.key").read_text().strip()
    url = "wss://" + sites["Hub"].split("://")[1] + "/agent"
    delay = 1
    async with aiohttp.ClientSession() as client:
        while True:
            try:
                async with client.ws_connect(url, heartbeat=15, max_msg_size=4096,
                        headers={"Authorization": "Bearer " + credential}) as ws:
                    agent_link=(asyncio.get_running_loop(),ws)
                    delay = 1
                    async for msg in ws:
                        data = msg.json()
                        if "game" in data:
                            if not suspended and game_room and data["game"]==game_room:
                                controllers.emit(data["slot"],data["mask"])
                            continue
                        if "qr" in data or "missing" in data:
                            if "qr" in data:
                                GLib.idle_add(show_code, data["qr"])
                            GLib.idle_add(set_absent, data.get("missing", False))
                            continue
                        loop = asyncio.get_running_loop()
                        done = loop.create_future()

                        def handle(event=data, result=done):
                            ok = False
                            deferred = False
                            def finish(value):
                                loop.call_soon_threadsafe(result.set_result, value)
                            try:
                                action = event["action"]
                                text = event.get("text", "")
                                member = event.get("member")
                                if action in ("SubEnglish","SubSpanish"):
                                    if current_app=="Viki":
                                        global subtitle_language
                                        subtitle_language = "es" if action=="SubSpanish" else "en"
                                        subtitles(subtitle_language,finish)
                                        deferred=True
                                    return False
                                if action=="OpenTemporary" and text in ("Games","Watch","Photos","Jellyfin","Prime","AmazonMusic","Music"):
                                    dispatch("Switch"+text,hint=member)
                                    ok=True
                                    return False
                                if action=="PlayAlbum":
                                    photos=music_mode and suspended
                                    dispatch("Music",route=text,approved=True,member=member)
                                    GLib.timeout_add(1500,album_ready,launch_generation,finish,photos)
                                    deferred=True
                                    return False
                                if action=="MusicFrame":
                                    ok=music_frame()
                                    return False
                                if action in ("TrackNext","TrackPrev","TrackPause"):
                                    classes={"TrackNext":"nextTrackButton","TrackPrev":"previousTrackButton","TrackPause":"playPauseButton"}
                                    ok=music_mode and music_button({classes[action]})
                                    return False
                                if action=="MusicShuffle":
                                    ok=music_button({"btnShuffleQueue"}) if music_mode and suspended else music_shuffle()
                                    return False
                                if action=="ChannelList":
                                    ok=[i for i in recent.items if i["app"] in ("Netflix","Viki","Watch","Nebula","Lingopie","Prime") and i.get("route")]
                                    return False
                                if action=="Channel":
                                    item=json.loads(text)
                                    if item["app"] in ("Jellyfin","Netflix","Viki","Watch","Nebula","Lingopie","Prime") and item["route"].startswith("/") and not item["route"].startswith("//"):
                                        dispatch(item["app"],route=item["route"],approved=True,member=member if item["app"]!="Netflix" else None)
                                        if item["app"] in ("Jellyfin","Netflix"):
                                            GLib.timeout_add(1600,channel_play,launch_generation,item["route"])
                                        ok=True
                                    return False
                                if action=="KidsBrowse":
                                    ok=show_kids(json.loads(text))
                                    return False
                                if action=="KidsKey":
                                    ok=kids_key(text,member)
                                    return False
                                if action=="KidsOpen":
                                    app,route=json.loads(text)
                                    if app in ("Netflix","Viki","Jellyfin") and route.startswith("/") and not route.startswith("//"):
                                        dispatch(app,route=route,member=member if app=="Jellyfin" else None)
                                        ok=True
                                    return False
                                if action=="ReturnApp":
                                    if suspended and saved_app:
                                        ok={"locked":"Music" if music_mode else current_app}
                                    else:
                                        ok=return_to_app()
                                    return False
                                if (action=="OpenShared" and text in ("Prime","AmazonMusic","Nebula","Lingopie")) or action=="OpenSaved" and text in ("Games","Watch","Photos","Lingopie","Nebula","Jellyfin","Prime","AmazonMusic","Music"):
                                    if suspended and saved_app and ("Music" if music_mode else current_app)==text:
                                        return_to_app()
                                    else:
                                        dispatch(text,route=requested_routes.pop(text,""),approved=True,member=member)
                                        if text=="Music":
                                            GLib.timeout_add(1000,music_ready,launch_generation,finish)
                                            deferred=True
                                            return False
                                    ok=True
                                    return False
                                if action=="FullVideo":
                                    ok=frame.play_video(full=True)
                                    return False
                                if action in ("FrameSettings","SaveFrame"):
                                    ok=frame.settings(text if action=="SaveFrame" else None)
                                    return False
                                if action in ("Pads","PairPad","ScanPads"):
                                    ok=controllers.inventory(action,text)
                                    return False
                                if action in ("InvitePlayer","GameRoom"):
                                    if game_room and player and not suspended:
                                        if action=="InvitePlayer":
                                            show_invite(text)
                                        ok=game_room
                                    return False
                                if action=="DismissInvite":
                                    dismiss_invite()
                                    ok=True
                                    return False
                                if action == "FrameTarget":
                                    ok = frame.target()
                                    return False
                                if action == "FrameArchived":
                                    ok = frame.archived(text)
                                    return False
                                if action in ("Timeline", "SeekTo", "SeekBack", "SeekForward"):
                                    if player and ((not suspended and not window.is_active()) or music_mode):
                                        try:
                                            ok = recent.timeline(current_app, current_origin, action, text)
                                        except (OSError, GLib.Error, ValueError):
                                            ok = False
                                        if not ok and action in ("SeekBack", "SeekForward") and netflix:
                                            ok = press(action, "")
                                    return False
                                if action == "Recent":
                                    ok = recent.listing()
                                    return False
                                if action in ("JellyfinRecent", "JellyfinSearch"):
                                    dispatch("Jellyfin" if action == "JellyfinRecent" else action, text, finish=finish,member=member)
                                    deferred = True
                                    return False
                                if action == "Resume":
                                    if text in search_choices and current_app == "Jellyfin" and player:
                                        ok = bool(search_choices[text][1].do_action(0))
                                        if ok:
                                            GLib.timeout_add(350, focus_details, command_number)
                                        return False
                                    item = next((i for i in recent.items if i["id"] == text), None)
                                    if item:
                                        if item["app"] == "Jellyfin":
                                            dispatch("Jellyfin", finish=finish, resume=item["title"],member=member if member and member.get("login") else None)
                                            deferred = True
                                        else:
                                            dispatch(item["app"], route=item["route"],member=member if item["app"]=="Viki" else None)
                                            ok = True
                                    return False
                                if event["action"] in KEYS or event["action"] in ("Move", "Click", "Type"):
                                    ok = press(event["action"], event.get("text", ""))
                                elif event["action"] in actions + ["Search", "NetflixSearch", "JellyfinSearch", "SwitchAmazonMusic", "SwitchPrime", "SwitchMusic", "SwitchNebula", "SwitchJellyfin", "SwitchWatch", "SwitchGames", "SwitchLingopie", "SwitchPhotos", "Frame", "Launcher", "Sequence", "Shuffle", "Moments"]:
                                    dispatch(event["action"], event.get("text", ""),member=member)
                                    ok = True
                            finally:
                                if not deferred:
                                    finish(ok)
                            return False

                        GLib.idle_add(handle)
                        await ws.send_json({"id": data["id"], "ok": await done})
            except (aiohttp.ClientError, OSError, ValueError, TypeError):
                pass
            agent_link=None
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
        button = Gtk.Button(label={"AmazonMusic":"Amazon Music","Prime":"Prime Video","Photos": "Immich", "VolumeDown": "Volume −", "VolumeUp": "Volume +"}.get(name, name))
        button.set_size_request(310 if columns == 3 else 364, 144 if index < 6 else 104)
        button.connect("clicked", lambda _, n=name: dispatch(n, from_launcher=True))
        button.add_css_class("tile-" + name)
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
        GLib.timeout_add_seconds(3, recovery_check)
        GLib.timeout_add_seconds(5, monitor)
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
        .house {background: rgba(6,16,24,.70); border-radius: 20px; padding: 18px 25px;}
        .house label {color: white; font-size: 25px;}
        .house label:first-child {font-size: 32px; font-weight: 650;}
        .house label:last-child {color: #9af0d4;}
        .photo-caption {background: rgba(6,16,24,0.68); color: white; border-radius: 18px; padding: 14px 24px; font-size: 29px; font-weight: 600;}
        .clock {background: rgba(6,16,24,0.62); border-radius: 25px; padding: 18px 32px;}
        .clock label {color: #ffffff; text-shadow: 0 1px 4px #000000;}
        .clock label:last-child {font-size: 19px; color: #a9ecdb;}
        button {background: #203747; color: #effbf9; font-weight: bold; border-radius: 24px;}
        button label {font-size: 36px;}
        .kid-card label {font-size: 29px;}
        .kid-card label.kid-source {font-size: 21px; font-weight: 500;}
        .tile-Netflix {background: #432735;}
        .tile-Prime {background:#104263;}
        .tile-Music {background:#513547;}
        .tile-Nebula {background: #153e59;}
        .tile-Viki {background: #19374f;}
        .tile-Jellyfin {background: #34294f;}
        .tile-Watch {background: #194044;}
        .tile-Games {background: #38325f;}
        .tile-Photos {background: #46332c;}
        .tile-Mute, .tile-VolumeDown, .tile-VolumeUp {background: #152632;}
        .tile-Mute label, .tile-VolumeDown label, .tile-VolumeUp label {font-size: 29px;}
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
    ("software", "download-updates-notify", "false"),
    ("desktop.notifications.application:/org/gnome/desktop/notifications/application/org-gnome-software/", "show-banners", "false"),
    ("desktop.notifications.application:/org/gnome/desktop/notifications/application/org-gnome-software/", "enable", "false"),
    ("settings-daemon.plugins.power", "sleep-inactive-ac-type", "nothing"),
    ("desktop.screensaver", "lock-enabled", "false"),
]:
    subprocess.run(["gsettings", "set", "org.gnome." + schema, key, value])
if os.environ.get("SOFAHELM_MIRROR") != "1":
    for status in sorted(pathlib.Path("/sys/class/drm").glob("card*-HDMI-A-*/status")):
        try:
            if status.read_text().strip() != "connected":
                continue
        except OSError:
            continue
        connector = "HDMI-" + status.parent.name.rsplit("-", 1)[1]
        if subprocess.run(["gdctl", "set", "-L", "--primary", "--scale",
                           os.environ.get("SOFAHELM_HDMI_SCALE", "1"), "-M", connector]).returncode == 0:
            break
server = ThreadingHTTPServer(("127.0.0.1", port), Remote)
(runtime / "sofahelm.url").write_text(f"http://127.0.0.1:{port}/#{token}\n")
threading.Thread(target=server.serve_forever, daemon=True).start()
app = Gtk.Application(application_id="org.sofahelm.Pilot")
app.connect("activate", activate)
app.run()
