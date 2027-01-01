"""Read-only, operator-scoped Immich preview selection."""
import asyncio
from collections import defaultdict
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


def eligible(a, source):
    return (a.get("type") == "IMAGE" and a.get("visibility") == "timeline"
            and a.get("isTrashed") is False and a.get("isArchived") is False
            and not a.get("isOffline") and (source != "favorites" or a.get("isFavorite") is True))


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
    async with lock, aiohttp.ClientSession(headers={"x-api-key": conf["key"]},
            timeout=aiohttp.ClientTimeout(total=10)) as client:
        async def get(path, query=None):
            async with client.request("POST" if query else "GET", base+path, json=query,
                                      allow_redirects=False) as response:
                if response.status != 200:
                    raise web.HTTPServiceUnavailable()
                return await response.json()
        if not queue or time.monotonic() > deadline or mode != previous_mode:
            if source in ("favorites", "timeline"):
                query = dict(type="IMAGE", visibility="timeline", size=300)
                if source == "favorites":
                    query["isFavorite"] = True
                assets = (await get("search/metadata", query))["assets"]["items"]
            else:
                assets = (await get("albums/" + source))["assets"]
            queue = order([(str(UUID(a["id"])), a.get("localDateTime") or "")
                           for a in assets if eligible(a, source)], mode)[::-1]
            deadline = time.monotonic() + 900
            previous_mode = mode
        if not queue:
            raise web.HTTPNoContent()
        asset, _ = queue.pop()
        if not eligible(await get("assets/"+asset), source):
            raise web.HTTPNoContent()
        async with client.get(base+"assets/"+asset+"/thumbnail?size=preview",
                              allow_redirects=False) as response:
            if response.status != 200 or response.content_type not in ("image/jpeg", "image/webp", "image/png"):
                raise web.HTTPServiceUnavailable()
            return web.Response(body=await response.read(), content_type=response.content_type,
                                headers={"Cache-Control": "no-store"})
