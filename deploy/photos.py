"""Read-only, operator-scoped Immich preview selection."""
import asyncio
from datetime import date
from urllib.parse import quote
from collections import defaultdict
import re
import json
from pathlib import Path
import random
import time
from uuid import UUID

import aiohttp
from aiohttp import web

config = Path("/etc/sofahelm-frame.json")
queue = []
deadline = 0
previous_mode = None
lock = asyncio.Lock()


def eligible(a, source, verified=False):
    return (a.get("type") == "IMAGE" and a.get("visibility") == "timeline"
            and a.get("isTrashed") is False and a.get("isArchived") is False
            and not a.get("isOffline") and (source != "favorites" or verified or a.get("isFavorite") is True))


def candidates(assets):
    """Favor camera pictures and variety without analyzing faces or downloading originals."""
    days = set()
    picks = []
    for a in assets:
        if not eligible(a, "timeline"):
            continue
        name = (a.get("originalPath") or "") + "/" + (a.get("originalFileName") or "")
        if re.search(r"screenshot|screen[ _-]?shot|screen capture|captura de pantalla|receipt|document scan", name, re.I):
            continue
        w, h = a.get("width") or 0, a.get("height") or 0
        if w and h and (min(w, h) < 600 or h > 2.4*w or w > 6*h):
            continue
        day = (a.get("localDateTime") or a["id"])[:10]
        if day not in days:
            days.add(day)
            picks.append(a)
    return picks


def order(items, mode):
    if mode == "Shuffle":
        random.shuffle(items)
    elif mode == "Moments":
        days = defaultdict(list)
        for item in items:
            days[item[1][:10]].append(item)
        groups = list(days.values())
        random.shuffle(groups)
        items = [x for group in groups for x in sorted(group, key=lambda v: v[1])]
    return items


def caption(asset):
    exif = asset.get("exifInfo") or {}
    parts = []
    for field in ("city", "state", "country"):
        value = " ".join((exif.get(field) or "").split())[:64]
        if value and value not in parts:
            parts.append(value)
    location = ", ".join(parts)
    for stamp in (asset.get("localDateTime"), exif.get("dateTimeOriginal")):
        try:
            taken = date.fromisoformat((stamp or "")[:10])
        except ValueError:
            continue
        return "  ·  ".join(filter(None, (location, taken.strftime("%b %-d, %Y"))))
    return location


async def preview(mode):
    global queue, deadline, previous_mode
    if not config.exists():
        raise web.HTTPNoContent()
    conf = json.loads(config.read_text())
    base = conf["url"].rstrip("/") + "/api/"
    if not base.startswith("https://"):
        raise web.HTTPServiceUnavailable()
    source = conf["source"]
    if source not in ("favorites", "timeline"):
        source = str(UUID(source))
    if mode == "Default":
        mode = conf.get("mode", "Sequence")
    async with lock, aiohttp.ClientSession(headers={"x-api-key": conf["key"]},
            timeout=aiohttp.ClientTimeout(total=10)) as client:
        async def get(path, query=None):
            async with client.request("POST" if query else "GET", base+path, json=query,
                                      allow_redirects=False) as response:
                if response.status != 200:
                    raise web.HTTPServiceUnavailable()
                return await response.json()
        if not queue or time.monotonic() > deadline or mode != previous_mode:
            if source == "timeline" and mode == "Shuffle":
                assets = candidates(await get("search/random", dict(type="IMAGE", visibility="timeline", size=100)))
            elif source in ("favorites", "timeline"):
                query = dict(type="IMAGE", visibility="timeline", size=300)
                if source == "favorites":
                    query["isFavorite"] = True
                assets = (await get("search/metadata", query))["assets"]["items"]
            else:
                assets = (await get("albums/" + source))["assets"]
            queue = order([(str(UUID(a["id"])), a.get("localDateTime") or "")
                           for a in assets if eligible(a, source, verified=True)], mode)[::-1]
            deadline = time.monotonic() + 900
            previous_mode = mode
        if not queue:
            raise web.HTTPNoContent()
        asset, _ = queue.pop()
        # Some Immich versions return isFavorite=false even in a filtered
        # Favorites response. Require both inclusion and inverse exclusion.
        if source == "favorites":
            for flag in (True, False):
                result = await get("search/metadata", dict(id=asset, type="IMAGE", size=2,
                                   visibility="timeline", isFavorite=flag))
                ids = [item["id"] for item in result["assets"]["items"]]
                if ids != ([asset] if flag else []):
                    raise web.HTTPNoContent()
        details = await get("assets/"+asset)
        if not eligible(details, source, verified=True):
            raise web.HTTPNoContent()
        async with client.get(base+"assets/"+asset+"/thumbnail?size=preview",
                              allow_redirects=False) as response:
            if response.status != 200 or response.content_type not in ("image/jpeg", "image/webp", "image/png"):
                raise web.HTTPServiceUnavailable()
            return web.Response(body=await response.read(), content_type=response.content_type,
                                headers={"Cache-Control": "no-store",
                                         "X-Frame-Asset": asset,
                                         "X-Frame-Caption": quote(caption(details), safe="")})


review_config = Path("/etc/sofahelm-review.json")
write_key = Path("/etc/sofahelm-frame-write.key")


async def update_frame(asset, action):
    """Only the paired action handler supplies an ID, from the room agent."""
    fields = {"FavoritePhoto": {"isFavorite": True}, "ArchivePhoto": {"visibility": "archive"}}
    if action != "ReviewPhoto" and (action not in fields or not write_key.exists()):
        raise web.HTTPForbidden()
    asset = str(UUID(asset))
    conf = json.loads(config.read_text())
    url = conf["url"].rstrip("/") + "/api/assets/" + asset
    if not url.startswith("https://"):
        raise web.HTTPServiceUnavailable()
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=6)) as client:
        async with client.get(url, headers={"x-api-key": conf["key"]}, allow_redirects=False) as response:
            if response.status != 200:
                raise web.HTTPConflict()
            before = await response.json()
            if before.get("id") != asset or not eligible(before, "timeline"):
                raise web.HTTPConflict()
        if action == "ReviewPhoto":
            review = json.loads(review_config.read_text())
            album = str(UUID(review["album"]))
            endpoint = conf["url"].rstrip("/") + "/api/albums/" + album + "/assets"
            async with client.put(endpoint, headers={"x-api-key": review["key"]},
                                  json={"ids":[asset]}, allow_redirects=False) as response:
                if response.status != 200:
                    raise web.HTTPBadGateway()
                result, = await response.json()
                if result.get("id") != asset or not (result.get("success") or result.get("error") == "duplicate"):
                    raise web.HTTPBadGateway()
            return
        async with client.put(url, headers={"x-api-key": write_key.read_text().strip()},
                              json=fields[action], allow_redirects=False) as response:
            if response.status != 200:
                raise web.HTTPBadGateway()
            after = await response.json()
            if after.get("id") != asset:
                raise web.HTTPBadGateway()
            if action == "ArchivePhoto" and after.get("visibility") != "archive":
                raise web.HTTPBadGateway()
