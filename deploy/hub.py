"""Single-room pilot controller behind a trusted private TLS proxy."""
import asyncio
import photos
import hmac
import json
import secrets
import time
from pathlib import Path
from aiohttp import web, WSMsgType

secret = Path("/etc/sofahelm.key").read_text().strip()
assert len(secret) >= 40
socket = None
ticket = None
sessions = {}
pending = {}
routes = web.RouteTableDef()


def auth(request, key):
    return hmac.compare_digest(request.headers.get("Authorization", "").encode(),
                               ("Bearer " + key).encode())


async def rotate(ws):
    global ticket
    ticket = (secrets.token_urlsafe(32), time.monotonic() + 120)
    await ws.send_json({"qr": ticket[0]})


async def refresh(ws):
    while True:
        await asyncio.sleep(110)
        await rotate(ws)


@routes.get("/frame")
async def frame(request):
    if not auth(request, secret):
        raise web.HTTPForbidden()
    mode = request.query.get("mode", "Default")
    if mode not in ("Default", "Sequence", "Shuffle", "Moments"):
        raise web.HTTPBadRequest()
    try:
        return await photos.preview(mode)
    except (OSError, ValueError, KeyError, photos.aiohttp.ClientError):
        raise web.HTTPServiceUnavailable()


@routes.get("/agent")
async def agent(request):
    global socket, ticket
    if not auth(request, secret):
        raise web.HTTPForbidden()
    ws = web.WebSocketResponse(heartbeat=15, max_msg_size=4096)
    await ws.prepare(request)
    if socket is not None:
        await socket.close()
    socket = ws
    await rotate(ws)
    task = asyncio.create_task(refresh(ws))
    try:
        async for msg in ws:
            if msg.type == WSMsgType.TEXT:
                data = msg.json()
                future = pending.get(data.get("id"))
                if future and not future.done():
                    future.set_result(data.get("ok") is True)
    finally:
        task.cancel()
        if socket is ws:
            socket = ticket = None
    return ws


@routes.get("/")
async def index(request):
    return web.Response(text=Path(__file__).with_name("phone.html").read_text(),
                        content_type="text/html", headers={
        "Cache-Control": "no-store", "Referrer-Policy": "no-referrer",
        "Content-Security-Policy": "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'"})


@routes.post("/pair")
async def pair(request):
    global ticket
    if socket is None or not ticket or ticket[1] <= time.monotonic() or not auth(request, ticket[0]):
        raise web.HTTPForbidden()
    ticket = None
    key = secrets.token_urlsafe(32)
    while len(sessions) >= 8:
        sessions.pop(next(iter(sessions)))
    sessions[key] = time.monotonic() + 8 * 3600
    await rotate(socket)
    return web.json_response({"key": key}, headers={"Cache-Control": "no-store"})


@routes.post("/control")
async def control(request):
    if not any(exp > time.monotonic() and auth(request, key) for key, exp in sessions.items()):
        raise web.HTTPForbidden()
    if socket is None or socket.closed or len(pending) >= 8:
        raise web.HTTPServiceUnavailable()
    body = await request.json()
    if not isinstance(body, dict):
        raise web.HTTPBadRequest()
    action = body.get("action")
    text = body.get("text", "")
    if action not in ("Netflix", "NetflixSearch", "Viki", "Home", "VolumeUp", "VolumeDown", "JellyfinSearch",
                      "Up", "Down", "Left", "Right", "Select", "Next", "Previous", "Back", "Escape", "PlayPause", "Mute", "Type", "Move", "Click", "Backspace", "Search", "Jellyfin", "Photos", "Watch", "SwitchWatch", "SwitchPhotos", "Frame", "Launcher", "Sequence", "Shuffle", "Moments") or not isinstance(text, str) or len(text) > 160:
        raise web.HTTPBadRequest()
    if action == "Type" and (not text.isprintable() or len(text) > 80):
        raise web.HTTPBadRequest()
    if action == "Move":
        try:
            delta = json.loads(text)
        except ValueError:
            raise web.HTTPBadRequest()
        if not isinstance(delta, list) or len(delta) != 2 or not all(
                type(v) is int and abs(v) <= 300 for v in delta):
            raise web.HTTPBadRequest()
    uid = secrets.token_hex(12)
    pending[uid] = future = asyncio.get_running_loop().create_future()
    try:
        await socket.send_json(dict(id=uid, action=action, text=text))
        if not await asyncio.wait_for(future, 15):
            raise web.HTTPConflict()
    except (TimeoutError, ConnectionError):
        raise web.HTTPServiceUnavailable()
    finally:
        pending.pop(uid, None)
    return web.Response(status=204)


app = web.Application(client_max_size=2048)
app.add_routes(routes)
if __name__ == "__main__":
    web.run_app(app, host="0.0.0.0", port=8080, access_log=None)
