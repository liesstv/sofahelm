"""Single-room pilot controller behind a trusted private TLS proxy."""
import asyncio
import re
import photos
import approvals
import identity
import kids
import hmac
import os
import json
import secrets
import time
from pathlib import Path
from aiohttp import web, WSMsgType

secret = Path(os.environ.get("SOFAHELM_KEY_FILE", "/etc/sofahelm.key")).read_text().strip()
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
    return not seats and (not any(exp > now for exp in sessions.values()) or now - last_seen > 90)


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
        return await photos.preview(mode,request.query.get("kind","IMAGE"))
    except (OSError, ValueError, KeyError, photos.aiohttp.ClientError):
        raise web.HTTPServiceUnavailable()


@routes.get("/frame-video")
async def frame_video(request):
    if not auth(request,secret):
        raise web.HTTPForbidden()
    return await photos.stream_video(request)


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


@routes.get("/oidc/callback")
async def login_callback(request):
    return await identity.callback(request, sessions)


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
# Keep a returning phone on the same controller after a brief network loss.
seat_ids = {}
seat_grace = {}


def choose_seat(room, sid, invited):
    now=time.monotonic()
    for key,(_,until) in list(seat_grace.items()):
        if key[0]!=room or until<=now:
            del seat_grace[key]
    old=seat_grace.pop((room,sid),None)
    if old and old[0] not in seats:
        return old[0]
    held={slot for slot,_ in seat_grace.values()}
    return next((i for i in range(1 if invited else 0,4) if i not in seats and i not in held),None)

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
        slot=seat_ids.get((room,sid))
        if slot is None:
            slot=choose_seat(room,sid,permitted is not None)
        if slot is None:
            await ws.send_json({"error":"All four phone slots are in use."})
            return ws
        previous=seats.get(slot)
        seats[slot]=ws
        seat_ids[room,sid]=slot
        if previous:
            await previous.close()
        await ws.send_json({"slot":slot+1})
        async def state(mask):
            await agent.send_json({"game":room,"slot":slot,"mask":mask})
        await state(0)
        rate=0
        start=time.monotonic()
        while seats.get(slot) is ws and socket is agent and not agent.closed and time.monotonic()<expiry:
            msg=await ws.receive(timeout=6)
            if msg.type!=WSMsgType.TEXT or not msg.data.isdecimal() or len(msg.data)>5 or int(msg.data)>65535:
                break
            now=time.monotonic()
            if now-start>=1:
                start,rate=now,0
            rate+=1
            if rate>120:break
            if seats.get(slot) is ws:await state(int(msg.data))
    except (TimeoutError,ConnectionError,TypeError,web.HTTPException):
        pass
    finally:
        if slot is not None and seats.get(slot) is ws:
            seats.pop(slot,None)
            seat_ids.pop((room,sid),None)
            seat_grace[room,sid]=(slot,time.monotonic()+20)
            if agent is not None and not agent.closed:
                await agent.send_json({"game":room,"slot":slot,"mask":None})
        await ws.close()
    return ws


def provider_hint(member, app):
    source = next((k for k,apps in identity.sources.items() if app in apps),None)
    if not source:
        return None
    email = identity.identifiers(member)[source]
    if not email:
        return None
    if source=="Amazon":
        return {"amazon":email}
    return {"issuer":identity.settings()["issuer"],"login":email}


def owner_login(request, app="Jellyfin"):
    owner = identity.profile(request) or {}
    if owner.get("role") != "owner":
        return None
    return provider_hint(owner,app)


def shared_access(request, app):
    person = identity.profile(request) or {}
    return (app in ("Prime", "AmazonMusic", "Lingopie", "Nebula")
            and person.get("role") == "member" and app in person.get("shared_apps", []))


async def open_saved(selected, request):
    if selected not in approvals.protected:
        raise web.HTTPForbidden()
    approvals.pending = None
    for seat in list(seats.values()):
        await seat.close()
    guests.clear()
    shared = shared_access(request, selected)
    hint = provider_hint(identity.profile(request), selected) if shared else owner_login(request,selected)
    if not await agent_request("OpenShared" if shared else "OpenSaved", selected, hint):
        raise web.HTTPConflict()


async def camera_call(path, text=None):
    import aiohttp
    try:
        connector=aiohttp.UnixConnector(path=os.environ.get("SOFAHELM_CAMERA_SOCKET", "/run/sofahelm-camera/view.sock"))
        async with aiohttp.ClientSession(connector=connector,timeout=aiohttp.ClientTimeout(total=3)) as client:
            async with client.request("GET" if text is None else "POST","http://localhost/"+path,data=text) as r:
                headers={"Cache-Control":"no-store"}
                for name in ("X-Camera","X-Ring","X-Remaining","Content-Type"):
                    if name in r.headers:
                        headers[name]=r.headers[name]
                return web.Response(body=await r.read(),status=r.status,headers=headers)
    except (aiohttp.ClientError,OSError,asyncio.TimeoutError):
        raise web.HTTPServiceUnavailable()


@routes.get("/camera")
async def camera(request):
    if not auth(request,secret):
        raise web.HTTPForbidden()
    return await camera_call("image")


def channel_key(item):
    title=" ".join(item["title"].casefold().split())
    return hmac.digest(secret.encode(), title.encode(), "sha256").hex()


def pick_channel(pools, played, previous):
    # Exhaust distinct titles before allowing repeats, even in tiny services.
    distinct={}
    for items in pools.values():
        for item in items:
            distinct.setdefault(channel_key(item), item)
    fresh=[item for k,item in distinct.items() if k not in played]
    if not fresh:
        fresh=[distinct[next(k for k in played if k in distinct)]]
    alternate=[m for m in fresh if m["app"]!=previous]
    eligible=alternate or fresh
    service=secrets.choice(sorted({item["app"] for item in eligible}))
    return secrets.choice([item for item in eligible if item["app"]==service])


channels = {}


async def surf(request, direction):
    member = identity.profile(request)
    if not member or member["role"]!="owner":
        raise web.HTTPForbidden()
    path = Path("/etc/sofahelm-channels.json")
    movies = json.loads(path.read_text()) if path.exists() else []
    movies = [m for m in movies if m.get("app")=="Jellyfin" and
              re.fullmatch(kids.patterns["Jellyfin"],m.get("route",""))]
    featured=Path("/etc/sofahelm-nebula.json")
    if featured.exists():
        movies.extend(m for m in json.loads(featured.read_text()) if m.get("app")=="Nebula"
                      and re.fullmatch(r"/videos/[a-zA-Z0-9_-]+",m.get("route",""))
                      and isinstance(m.get("title"),str) and 0<len(m["title"])<=150)
    recent = await agent_request("ChannelList")
    if not isinstance(recent,list):
        raise web.HTTPConflict()
    pools = {}
    for item in movies + recent:
        if item["app"] not in member["hidden"]:
            pools.setdefault(item["app"],[]).append(item)
    if not pools:
        raise web.HTTPNotFound()
    history = channels.setdefault(member["id"],[])
    going_back=direction=="back" and len(history)>1
    if going_back:
        history.pop()
        pick=history[-1]
    else:
        previous=history[-1]["app"] if history else ""
        played=identity.channel_history(member["id"])
        pick=pick_channel(pools,played,previous)
    hint = owner_login(request,pick["app"])
    if pick["app"]=="Viki" and member.get("subtitles") in ("en","es"):
        hint={"subtitles":member["subtitles"]}
    if not await agent_request("Channel",json.dumps(pick),hint):
        raise web.HTTPConflict()
    if not going_back:
        history.append(pick)
        del history[:-30]
        key=channel_key(pick)
        identity.channel_history(member["id"],([k for k in played if k!=key]+[key])[-30:])
    return web.json_response({"title":pick["title"],"app":pick["app"]},headers=identity.headers)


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
            if identity.enrolled(request) or shared_access(request, result["locked"]):
                await open_saved(result["locked"],request)
                return web.json_response({"opened": result["locked"]}, headers=identity.headers)
            approvals.ask(result["locked"])
            result=json.loads(approvals.status(request).body)|{"locked":result["locked"]}
        return web.json_response(result,headers={"Cache-Control":"no-store"})
    if action in ("Albums","PlayAlbum"):
        if not identity.enrolled(request):
            raise web.HTTPForbidden()
        library=json.loads(Path("/etc/sofahelm-music.json").read_text())
        if action=="Albums":
            return web.json_response({"albums":library["albums"]},headers=identity.headers)
        if text not in library["albums"] or not re.fullmatch("[0-9a-f]{32}",text):
            raise web.HTTPBadRequest()
        route="/web/#/details?id="+text+"&serverId="+library["server"]
        if not await agent_request("PlayAlbum",route,owner_login(request)):
            raise web.HTTPConflict()
        return web.Response(status=204)
    if action in ("MusicFrame","TrackNext","TrackPrev","TrackPause"):
        if not await agent_request(action):
            raise web.HTTPConflict()
        return web.Response(status=204)
    if action=="MusicShuffle":
        if not await agent_request("MusicShuffle"):
            raise web.HTTPConflict()
        return web.Response(status=204)
    if action=="Surf":return await surf(request,text)
    if action=="KidsBrowse":
        items = list(kids.catalog().values())[:12]
        if not items or not await agent_request("KidsBrowse",json.dumps(items)):
            raise web.HTTPConflict()
        return web.Response(status=204)
    if action=="KidsKey":
        if text not in ("Up","Down","Left","Right","Select"):
            raise web.HTTPBadRequest()
        if not await agent_request("KidsKey",text,owner_login(request)):
            raise web.HTTPConflict()
        return web.Response(status=204)
    if action=="KidsCatalog":
        return web.json_response({"items":[dict(id=k,title=v["title"],rating=v["rating"],app=v["app"]) for k,v in kids.catalog().items()]},headers=identity.headers)
    if action=="KidsOpen":
        item=kids.catalog().get(text)
        if not item:raise web.HTTPForbidden()
        if not await agent_request("KidsOpen",json.dumps([item["app"],item["route"]]),owner_login(request)):raise web.HTTPConflict()
        return web.Response(status=204)
    if action in ("Cameras","ShowCamera"):
        if not identity.profile(request):
            raise web.HTTPForbidden()
        return await camera_call("list") if action=="Cameras" else await camera_call("show",text)
    if action=="Identifiers":
        return identity.sign_in_settings(request)
    if isinstance(action,str) and action.startswith("SaveIdentifier/"):
        return identity.sign_in_settings(request,action.split("/",1)[1],text)
    if action=="SaveApps":return identity.save_apps(request,text)
    if action=="SignIn":return identity.start(session_id(bearer[7:]))
    if action=="SignOut":return identity.signout(request)
    if action=="ApprovalStatus":return approvals.status(request)
    if action in approvals.protected:
        if identity.enrolled(request) or shared_access(request, action):
            await open_saved(action,request)
            manual=any(action in apps for apps in identity.sources.values()) and not (provider_hint(identity.profile(request),action) if shared_access(request,action) else owner_login(request,action))
            return web.Response(status=204,headers={"X-SofaHelm-Entry":"manual" if manual else "auto"})
        person=identity.profile(request)
        if person and any(action in apps for apps in identity.sources.values()):
            approvals.pending=None
            for seat in list(seats.values()):
                await seat.close()
            guests.clear()
            hint=provider_hint(person,action)
            if not await agent_request("OpenTemporary",action,hint):
                raise web.HTTPConflict()
            return web.Response(status=204,headers={"X-SofaHelm-Entry":"auto" if hint else "manual"})
        approvals.ask(action)
        return approvals.status(request)
    if action in ("Approve","Deny"):
        selected=approvals.decide(request,text)
        if action=="Deny":return web.Response(status=204)
        await open_saved(selected,request)
        return web.json_response({"opened":selected},headers={"Cache-Control":"no-store"})
    if action == "InvitePlayer":
        return await game_invite()
    if action not in ("SubEnglish","SubSpanish","FullVideo","FrameSettings","SaveFrame","Games","Pads","PairPad","ScanPads","DismissInvite","Timeline", "SeekTo", "SeekBack", "SeekForward", "FavoritePhoto", "PrepareArchive", "ArchivePhoto", "Recent", "Resume", "JellyfinRecent", "Netflix", "NetflixSearch", "Viki", "Home", "VolumeUp", "VolumeDown", "JellyfinSearch",
                      "Up", "Down", "Left", "Right", "Select", "Next", "Previous", "Back", "Escape", "PlayPause", "Mute", "Type", "Move", "Click", "Backspace", "Search", "Jellyfin", "Photos", "Watch", "SwitchJellyfin", "SwitchWatch", "SwitchNebula", "SwitchMusic", "SwitchAmazonMusic", "SwitchPrime", "SwitchPhotos", "SwitchGames","SwitchLingopie", "Frame", "Launcher", "Sequence", "Shuffle", "Moments") or not isinstance(text, str) or len(text) > 160:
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
    if action in ("Home", "Frame", "Launcher", "Games", "Netflix", "NetflixSearch", "Viki", "Jellyfin", "JellyfinSearch", "Watch", "Photos", "Search", "SwitchWatch", "SwitchNebula", "SwitchMusic", "SwitchAmazonMusic", "SwitchPrime", "SwitchPhotos", "SwitchGames","SwitchLingopie", "Sequence", "Shuffle", "Moments", "Resume", "JellyfinRecent"):
        approvals.pending=None
        for seat in list(seats.values()):
            await seat.close()
        guests.clear()
    if action in ("FavoritePhoto", "PrepareArchive", "ArchivePhoto", "ReviewPhoto"):
        return await photo_action(session_id(bearer[7:]), action, text)
    if action in ("Viki","Search","Resume"):
        language=(identity.profile(request) or {}).get("subtitles")
        hint=owner_login(request) if action=="Resume" else None
        if language in ("es","en"):
            hint={**(hint or {}),"subtitles":language}
        result=await agent_request(action,text,hint)
    elif action in ("Jellyfin","JellyfinSearch","JellyfinRecent"):
        result = await agent_request(action, text, owner_login(request))
    else:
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


async def agent_request(action, text="", member=None):
    if socket is None or socket.closed:
        raise web.HTTPServiceUnavailable()
    uid = secrets.token_hex(12)
    pending[uid] = future = asyncio.get_running_loop().create_future()
    try:
        event = dict(id=uid, action=action, text=text)
        if member:
            event["member"] = member
        await socket.send_json(event)
        return await asyncio.wait_for(future, 18)
    except (TimeoutError, ConnectionError):
        raise web.HTTPServiceUnavailable()
    finally:
        pending.pop(uid, None)



app = web.Application(client_max_size=2048)
app.add_routes(routes)
if __name__ == "__main__":
    web.run_app(app, host="0.0.0.0", port=int(os.environ.get("SOFAHELM_PORT","8080")), access_log=None)
