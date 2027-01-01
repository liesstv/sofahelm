"""Single-room pilot controller behind a trusted private TLS proxy."""
import asyncio
import photos
import approvals
import hmac
import os
import json
import secrets
import time
from pathlib import Path
from aiohttp import web, WSMsgType

secret = Path("/etc/sofahelm.key").read_text().strip()
assert len(secret) >= 40
socket = None
ticket = None
session_file = Path(os.environ["RUNTIME_DIRECTORY"]) / "pairs" if __name__ == "__main__" and "RUNTIME_DIRECTORY" in os.environ else None
sessions = json.loads(session_file.read_text()) if session_file and session_file.exists() else {}


def session_id(key):
    return hmac.digest(secret.encode(), key.encode(), "sha256").hex()


def remember(key):
    sessions[session_id(key)] = time.monotonic() + 8 * 3600
    if session_file:
        tmp = session_file.with_suffix(".tmp")
        tmp.write_text(json.dumps(sessions))
        tmp.replace(session_file)


pending = {}
confirmations = {}
routes = web.RouteTableDef()


def auth(request, key):
    return hmac.compare_digest(request.headers.get("Authorization", "").encode(),
                               ("Bearer " + key).encode())


last_seen = time.monotonic() if sessions else 0
missing = not bool(sessions)


def phone_missing():
    now = time.monotonic()
    return not any(exp > now for exp in sessions.values()) or now - last_seen > 90


async def presence(ws):
    global missing
    absent = phone_missing()
    if absent != missing and ws is socket and not ws.closed:
        missing = absent
        await ws.send_json({"missing": missing})


async def rotate(ws):
    global ticket, missing
    ticket = (secrets.token_urlsafe(32), time.monotonic() + 120)
    missing = phone_missing()
    await ws.send_json({"qr": ticket[0], "missing": missing})


async def refresh(ws):
    while True:
        await asyncio.sleep(5)
        if ws is not socket:
            return
        if ticket and ticket[1] <= time.monotonic() + 10:
            await rotate(ws)
        else:
            await presence(ws)


@routes.get("/house")
async def house(request):
    if not auth(request,secret):raise web.HTTPForbidden()
    try:
        data=json.loads(Path("/var/lib/sofahelm-house/summary.json").read_text())
        if abs(time.time()-data["at"])<1200:
            return web.json_response(data,headers={"Cache-Control":"no-store"})
    except (OSError,ValueError,KeyError):
        pass
    return web.Response(status=204)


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
                if data.get("unlock") in approvals.protected:
                    approvals.ask(data["unlock"])
                    continue
                future = pending.get(data.get("id"))
                if future and not future.done():
                    future.set_result(data.get("ok"))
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
    global ticket, missing
    if socket is None or not ticket or ticket[1] <= time.monotonic() or not auth(request, ticket[0]):
        raise web.HTTPForbidden()
    ticket = None
    key = secrets.token_urlsafe(32)
    while len(sessions) >= 8:
        sessions.pop(next(iter(sessions)))
    global last_seen
    last_seen = time.monotonic()
    remember(key)
    await rotate(socket)
    return web.json_response({"key": key}, headers={"Cache-Control": "no-store"})


invite = None
seats = {}
guests = {}


async def game_invite():
    global invite
    code = "play-" + secrets.token_urlsafe(24)
    room = await agent_request("InvitePlayer", code)
    if not isinstance(room, str):
        raise web.HTTPConflict()
    invite = (code, room, time.monotonic()+90)
    return web.Response(status=204)


@routes.post("/join")
async def join_game(request):
    global invite
    if not invite or invite[2] <= time.monotonic() or not auth(request,invite[0]):
        raise web.HTTPForbidden()
    _,room,_ = invite
    invite = None
    if await agent_request("GameRoom") != room:
        raise web.HTTPConflict()
    await agent_request("DismissInvite")
    token=secrets.token_urlsafe(32)
    while len(guests)>=16:
        guests.pop(next(iter(guests)))
    guests[session_id(token)] = (room,time.monotonic()+4*3600)
    return web.json_response({"key":token},headers={"Cache-Control":"no-store"})


@routes.get("/gamepad")
async def gamepad(request):
    ws = web.WebSocketResponse(max_msg_size=256,heartbeat=12)
    await ws.prepare(request)
    slot=None
    room=None
    agent=socket
    try:
        token=await ws.receive_str(timeout=5)
        sid=session_id(token)
        permitted,expiry=guests.get(sid,(None,sessions.get(sid,0)))
        if expiry<=time.monotonic() or agent is None or agent.closed:
            return ws
        room=await agent_request("GameRoom")
        if not isinstance(room,str) or (permitted and room!=permitted):
            await ws.send_json({"error":"Open Games on the TV first."})
            return ws
        slot=next((i for i in range(4) if i not in seats),None)
        if slot is None:
            await ws.send_json({"error":"All four phone slots are in use."})
            return ws
        seats[slot]=ws
        await ws.send_json({"slot":slot+1})
        async def state(mask):
            await agent.send_json({"game":room,"slot":slot,"mask":mask})
        await state(0)
        rate=0
        start=time.monotonic()
        while socket is agent and not agent.closed and time.monotonic()<expiry:
            msg=await ws.receive(timeout=6)
            if msg.type!=WSMsgType.TEXT or not msg.data.isdecimal() or len(msg.data)>5 or int(msg.data)>65535:
                break
            now=time.monotonic()
            if now-start>=1:
                start,rate=now,0
            rate+=1
            if rate>120:break
            await state(int(msg.data))
    except (TimeoutError,ConnectionError,TypeError,web.HTTPException):
        pass
    finally:
        if slot is not None:
            seats.pop(slot,None)
            if agent is not None and not agent.closed:
                await agent.send_json({"game":room,"slot":slot,"mask":None})
        await ws.close()
    return ws


@routes.post("/control")
async def control(request):
    bearer = request.headers.get("Authorization", "")
    if not bearer.startswith("Bearer ") or sessions.get(session_id(bearer[7:]), 0) <= time.monotonic():
        raise web.HTTPForbidden()
    global last_seen
    last_seen = time.monotonic()
    if socket is None or socket.closed or len(pending) >= 8:
        raise web.HTTPServiceUnavailable()
    await presence(socket)
    body = await request.json()
    if not isinstance(body, dict):
        raise web.HTTPBadRequest()
    action = body.get("action")
    text = body.get("text", "")
    if action == "Heartbeat":
        return web.Response(status=204)
    if not isinstance(text,str) or len(text)>160:raise web.HTTPBadRequest()
    if action=="ReturnApp":
        result=await agent_request("ReturnApp")
        if not isinstance(result,dict):raise web.HTTPConflict()
        if result.get("locked"):
            approvals.ask(result["locked"])
            result=json.loads(approvals.status(request).body)|{"locked":result["locked"]}
        return web.json_response(result,headers={"Cache-Control":"no-store"})
    if action=="Enroll":return approvals.enroll(text)
    if action=="ApprovalStatus":return approvals.status(request)
    if action in approvals.protected:
        approvals.ask(action)
        return approvals.status(request)
    if action in ("Approve","Deny"):
        selected=approvals.decide(request,text)
        if action=="Deny":return web.Response(status=204)
        for seat in list(seats.values()):await seat.close()
        guests.clear()
        if not await agent_request("OpenSaved",selected):
            raise web.HTTPConflict()
        return web.json_response({"opened":selected},headers={"Cache-Control":"no-store"})
    if action == "InvitePlayer":
        return await game_invite()
    if action not in ("FrameSettings","SaveFrame","Games","Pads","PairPad","ScanPads","DismissInvite","Timeline", "SeekTo", "SeekBack", "SeekForward", "FavoritePhoto", "PrepareArchive", "ArchivePhoto", "Recent", "Resume", "JellyfinRecent", "Netflix", "NetflixSearch", "Viki", "Home", "VolumeUp", "VolumeDown", "JellyfinSearch",
                      "Up", "Down", "Left", "Right", "Select", "Next", "Previous", "Back", "Escape", "PlayPause", "Mute", "Type", "Move", "Click", "Backspace", "Search", "Jellyfin", "Photos", "Watch", "SwitchWatch", "SwitchPhotos", "SwitchGames","SwitchLingopie", "Frame", "Launcher", "Sequence", "Shuffle", "Moments") or not isinstance(text, str) or len(text) > 160:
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
    if action in ("Home", "Frame", "Launcher", "Games", "Netflix", "NetflixSearch", "Viki", "Jellyfin", "JellyfinSearch", "Watch", "Photos", "Search", "SwitchWatch", "SwitchPhotos", "SwitchGames","SwitchLingopie", "Sequence", "Shuffle", "Moments", "Resume", "JellyfinRecent"):
        approvals.pending=None
        for seat in list(seats.values()):
            await seat.close()
        guests.clear()
    if action in ("FavoritePhoto", "PrepareArchive", "ArchivePhoto"):
        return await photo_action(session_id(bearer[7:]), action, text)
    result = await agent_request(action, text)
    if isinstance(result, dict) and action in ("FrameSettings","SaveFrame","Pads", "PairPad", "ScanPads", "Timeline", "Recent", "JellyfinRecent", "JellyfinSearch"):
        return web.json_response(result, headers={"Cache-Control": "no-store"})
    if result is not True:
        raise web.HTTPConflict()
    return web.Response(status=204)


async def photo_action(sid, action, text):
    expected = None
    if action == "ArchivePhoto":
        check = confirmations.pop(sid, None)
        if not check or check[0] != text or check[1] <= time.monotonic():
            raise web.HTTPConflict()
        expected = check[2]
    asset = await agent_request("FrameTarget")
    if not isinstance(asset, str) or not asset or (expected and asset != expected):
        raise web.HTTPConflict()
    if action == "PrepareArchive":
        code = secrets.token_urlsafe(24)
        confirmations[sid] = (code, time.monotonic()+25, asset)
        return web.json_response({"confirmation": code}, headers={"Cache-Control": "no-store"})
    try:
        await photos.update_frame(asset, action)
    except (OSError, ValueError, KeyError, photos.aiohttp.ClientError):
        raise web.HTTPBadGateway()
    if action == "ArchivePhoto":
        await agent_request("FrameArchived", asset)
    return web.Response(status=204)


async def agent_request(action, text=""):
    if socket is None or socket.closed:
        raise web.HTTPServiceUnavailable()
    uid = secrets.token_hex(12)
    pending[uid] = future = asyncio.get_running_loop().create_future()
    try:
        await socket.send_json(dict(id=uid, action=action, text=text))
        return await asyncio.wait_for(future, 18)
    except (TimeoutError, ConnectionError):
        raise web.HTTPServiceUnavailable()
    finally:
        pending.pop(uid, None)



app = web.Application(client_max_size=2048)
app.add_routes(routes)
if __name__ == "__main__":
    web.run_app(app, host="0.0.0.0", port=8080, access_log=None)
