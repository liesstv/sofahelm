"""Run in the deployment directory with python3 -m unittest test_hub."""
import unittest
from unittest.mock import patch
from aiohttp.test_utils import AioHTTPTestCase

with patch("pathlib.Path.read_text", return_value="x" * 64):
    import hub


class TestHub(AioHTTPTestCase):
    async def get_application(self):
        app = hub.web.Application()
        app.add_routes(hub.routes)
        return app

    async def test_room(self):
        self.assertEqual((await self.client.get("/frame")).status, 403)
        import asyncio
        def header(key):
            return {"Authorization": "Bearer " + key}

        self.assertEqual((await self.client.get("/agent")).status, 403)
        ws = await self.client.ws_connect("/agent", headers=header(hub.secret))
        code = (await ws.receive_json())["qr"]
        hub.ticket = (code, 0)
        self.assertEqual((await self.client.post("/pair", headers=header(code))).status, 403)
        await hub.rotate(hub.socket)
        code = (await ws.receive_json())["qr"]
        claim = await self.client.post("/pair", headers=header(code))
        self.assertEqual(claim.status, 200)
        key = (await claim.json())["key"]
        self.assertNotEqual(code, (await ws.receive_json())["qr"])
        self.assertFalse(hub.phone_missing())
        with patch.object(hub.time, "monotonic", return_value=hub.last_seen + 91):
            self.assertTrue(hub.phone_missing())
        self.assertEqual((await self.client.post("/control", headers=header(key), json={"action":"Heartbeat"})).status, 204)
        self.assertEqual((await self.client.post("/pair", headers=header(code))).status, 403)
        self.assertEqual((await self.client.post("/control")).status, 403)
        self.assertEqual((await self.client.post("/control", headers=header(key),
                                                json={"action": "unsupported"})).status, 400)
        for action in ("Cameras","ShowCamera"):
            self.assertEqual((await self.client.post("/control",headers=header(key),json={"action":action})).status,403)
        self.assertEqual((await self.client.get("/camera",headers=header(key))).status,403)
        from unittest.mock import AsyncMock
        with patch.object(hub, "agent_request", AsyncMock(return_value=True)) as agent:
            guest = await self.client.post("/control", headers=header(key), json={"action":"Lingopie"})
            self.assertFalse((await guest.json())["enrolled"])
            agent.assert_not_called()
            member={"role":"member","shared_apps":["Nebula","Jellyfin","AmazonMusic"],"subtitles":"es"}
            with patch.object(hub.identity,"profile",return_value=member):
                self.assertFalse(hub.shared_access(None,"Jellyfin"))
                self.assertFalse(hub.shared_access(None,"Prime"))
                for app in ("Nebula","Viki"):
                    response=await self.client.post("/control",headers=header(key),json={"action":app})
                    self.assertEqual(response.status,204)
                    if app=="Nebula":
                        agent.assert_called_with("OpenShared",app,None)
                    else:
                        agent.assert_called_with("Viki","",{"subtitles":"es"})
            with patch.object(hub.identity, "enrolled", return_value=True):
                for app in hub.approvals.protected:
                    direct = await self.client.post("/control", headers=header(key), json={"action":app})
                    self.assertEqual(direct.status, 204)
                    agent.assert_called_with("OpenSaved", app, None)
                    self.assertIsNone(hub.approvals.pending)
                agent.side_effect = [{"locked":"Lingopie"}, True]
                resume = await self.client.post("/control", headers=header(key), json={"action":"ReturnApp"})
                self.assertEqual(await resume.json(), {"opened":"Lingopie"})
        for action, text in [("Move", "[999,0]"), ("Move", "[true,5]"), ("Move", "bad"),
                             ("Type", "test\n"), ("Sound", "")]:
            response = await self.client.post("/control", headers=header(key),
                                              json={"action": action, "text": text})
            self.assertEqual(response.status, 400)
        request = asyncio.ensure_future(self.client.post("/control", headers=header(key),
                                                        json={"action": "Home"}))
        event = await asyncio.wait_for(ws.receive_json(), 2)
        self.assertEqual(event["action"], "Home")
        await ws.send_json({"id": event["id"], "ok": True})
        self.assertEqual((await request).status, 204)
        self.assertNotIn(key, hub.sessions)
        request = asyncio.ensure_future(self.client.post("/control", headers=header(key),
                                                        json={"action": "Recent"}))
        event = await asyncio.wait_for(ws.receive_json(), 2)
        self.assertEqual(event["action"], "Recent")
        await ws.send_json({"id": event["id"], "ok": {"items": []}})
        reply = await request
        self.assertEqual(reply.headers["Cache-Control"], "no-store")
        self.assertEqual(await reply.json(), {"items": []})
        await ws.close()


class TestPhotoScope(unittest.TestCase):
    def test_filters(self):
        asset = dict(type="IMAGE", visibility="timeline", isTrashed=False, isArchived=False, isFavorite=True)
        self.assertTrue(hub.photos.eligible(asset, "favorites"))
        for changes in [dict(type="VIDEO"), dict(isArchived=True), dict(isTrashed=True),
                        dict(isOffline=True), dict(visibility="locked"), dict(isFavorite=False)]:
            self.assertFalse(hub.photos.eligible(asset | changes, "favorites"))

    def test_video_scope(self):
        video=dict(type="VIDEO",visibility="timeline",isTrashed=False,isArchived=False,id="a")
        self.assertTrue(hub.photos.eligible(video,"timeline",kind="VIDEO"))
        for change in (dict(visibility="locked"),dict(isTrashed=True),dict(isArchived=True),dict(isOffline=True)):
            self.assertFalse(hub.photos.eligible(video|change,"timeline",kind="VIDEO"))
        self.assertFalse(hub.photos.candidates([video|dict(originalFileName="Screen Recording.mp4")],"VIDEO"))

    def test_groups(self):
        items = [("b", "2026-04-25T11"), ("x", "2026-05-10T12"), ("a", "2026-04-25T09")]
        grouped = hub.photos.order(items, "Moments")
        self.assertIn("ab", "".join(i[0] for i in grouped))

    def test_shuffle(self):
        a = dict(id="a", type="IMAGE", visibility="timeline", isTrashed=False,
                 isArchived=False, localDateTime="2020-01-01T01", width=1920, height=1080)
        self.assertEqual(hub.photos.candidates([
            a | dict(originalFileName="Screenshot-12.png"),
            a | dict(width=12), a | dict(visibility="locked"), a, a | dict(id="b")]), [a])

    def test_caption(self):
        exif = dict(city="Montréal", state="Québec", country="Canada", latitude=1,
                    longitude=2, dateTimeOriginal="2025-01-02T02:30:00Z")
        self.assertEqual(hub.photos.caption(dict(exifInfo=exif, localDateTime="2025-01-01T21:30:00")),
                         "Montréal, Québec, Canada  ·  Jan 1, 2025")
        self.assertEqual(hub.photos.caption(dict(exifInfo=dict(city="Berlin", state="Berlin"))), "Berlin")
        self.assertEqual(hub.photos.caption(dict(localDateTime="invalid")), "")
        self.assertEqual(hub.photos.caption(dict(exifInfo=None)), "")


class TestFrameActions(unittest.IsolatedAsyncioTestCase):
    async def test_confirmation(self):
        import json
        from aiohttp import web
        with patch.object(hub, "agent_request", return_value="one") as agent, patch.object(hub.photos, "update_frame") as write:
            reply = await hub.photo_action("phone", "PrepareArchive", "")
            code = json.loads(reply.body)["confirmation"]
            with self.assertRaises(web.HTTPConflict):
                await hub.photo_action("other", "ArchivePhoto", code)
            agent.return_value = "two"
            with self.assertRaises(web.HTTPConflict):
                await hub.photo_action("phone", "ArchivePhoto", code)
            write.assert_not_awaited()
            reply = await hub.photo_action("phone", "PrepareArchive", "")
            code = json.loads(reply.body)["confirmation"]
            await hub.photo_action("phone", "ArchivePhoto", code)
            write.assert_awaited_once_with("two", "ArchivePhoto")
            agent.assert_awaited_with("FrameArchived", "two")
            with self.assertRaises(web.HTTPConflict):
                await hub.photo_action("phone", "ArchivePhoto", code)
            await hub.photo_action("phone", "FavoritePhoto", "ignored")
            write.assert_awaited_with("two", "FavoritePhoto")

    async def test_native_fields(self):
        from unittest.mock import MagicMock
        asset = "c78227dd-084b-42fe-9c78-d6b8fb50ea10"
        photos = hub.photos
        client = MagicMock()
        read = client.get.return_value.__aenter__.return_value
        read.status = 200
        read.json.return_value = dict(id=asset, visibility="timeline", type="IMAGE",
                                      isArchived=False, isTrashed=False)
        saved = client.put.return_value.__aenter__.return_value
        saved.status = 200
        saved.json.return_value = dict(id=asset, visibility="archive")
        with patch.object(photos, "write_key") as key, patch.object(photos, "config") as config, patch.object(photos.aiohttp, "ClientSession") as session:
            session.return_value.__aenter__.return_value = client
            config.read_text.return_value = '{"url":"https://room.invalid","key":"read"}'
            key.read_text.return_value = "write"
            for action, fields in [("FavoritePhoto", {"isFavorite": True}), ("ArchivePhoto", {"visibility":"archive"})]:
                await photos.update_frame(asset, action)
                client.put.assert_called_with("https://room.invalid/api/assets/"+asset,
                                               headers={"x-api-key":"write"}, json=fields, allow_redirects=False)

            with patch.object(photos, "review_config") as review:
                album = "36d5cb04-a23e-489a-aee3-c790f8d6c2c6"
                review.read_text.return_value = '{"album":"'+album+'","key":"add"}'
                saved.json.return_value = [{"id":asset, "success":True}]
                await photos.update_frame(asset,"ReviewPhoto")
                client.put.assert_called_with("https://room.invalid/api/albums/"+album+"/assets",
                                               headers={"x-api-key":"add"},json={"ids":[asset]},allow_redirects=False)


class TestGuest(AioHTTPTestCase):
    async def get_application(self):
        app = hub.web.Application()
        app.add_routes(hub.routes)
        return app

    async def test_gamepad_only(self):
        import asyncio

        def auth(key):
            return {"Authorization": "Bearer "+key}

        ws = await self.client.ws_connect("/agent", headers=auth(hub.secret))
        qr = (await ws.receive_json())["qr"]
        claim = await self.client.post("/pair", headers=auth(qr))
        owner = (await claim.json())["key"]
        await ws.receive_json()

        async def answer(action, value):
            event = await ws.receive_json(timeout=3)
            self.assertEqual(event["action"], action)
            await ws.send_json(dict(id=event["id"], ok=value))
            return event

        start = asyncio.create_task(self.client.post("/control", headers=auth(owner), json={"action":"InvitePlayer"}))
        code = (await answer("InvitePlayer", "room1"))["text"]
        self.assertEqual((await start).status, 204)
        self.assertEqual((await self.client.post("/pair", headers=auth(code))).status, 403)
        join = asyncio.create_task(self.client.post("/join",headers=auth(code)))
        await answer("GameRoom", "room1")
        await answer("DismissInvite", True)
        guest = (await (await join).json())["key"]
        self.assertEqual((await self.client.post("/join", headers=auth(code))).status, 403)
        for action in ("Home","Recent","InvitePlayer","PrepareArchive","PairPad"):
            reply=await self.client.post("/control",headers=auth(guest),json=dict(action=action))
            self.assertEqual(reply.status,403)
        clients=[]
        # The invited controller can arrive first without taking Player 1.
        for index,key in ((1,guest),(0,owner)):
            pad=await self.client.ws_connect("/gamepad")
            await pad.send_str(key)
            await answer("GameRoom","room1")
            self.assertEqual((await pad.receive_json(timeout=3))["slot"],index+1)
            self.assertEqual((await ws.receive_json(timeout=3))["mask"],0)
            await pad.send_str("1025")
            self.assertEqual(await ws.receive_json(timeout=3),dict(game="room1",slot=index,mask=1025))
            clients.append(pad)
        self.assertFalse(hub.phone_missing())
        for pad in clients:
            await pad.close()
            self.assertIsNone((await ws.receive_json(timeout=3))["mask"])
        pad=await self.client.ws_connect("/gamepad")
        await pad.send_str(guest)
        await answer("GameRoom","room1")
        self.assertEqual((await pad.receive_json(timeout=3))["slot"],2)
        self.assertEqual((await ws.receive_json(timeout=3))["mask"],0)
        await pad.close()
        self.assertIsNone((await ws.receive_json(timeout=3))["mask"])
        pad=await self.client.ws_connect("/gamepad")
        await pad.send_str(guest)
        await answer("GameRoom","another")
        self.assertIn("error",await pad.receive_json(timeout=3))
        await pad.close()
        await ws.close()


class TestUnlock(unittest.TestCase):
    def test_private_session(self):
        import json, tempfile, time
        from pathlib import Path
        from types import SimpleNamespace
        from aiohttp import web
        a=hub.approvals
        owner=SimpleNamespace(cookies={"test":"yes"})
        other=SimpleNamespace(cookies={})
        with patch.object(a.identity,"profile",lambda r: {"role":"owner","name":"test"} if r is owner else None), patch.object(a,"pending",None):
            for app in a.protected:
                a.ask(app)
                code=json.loads(a.status(owner).body)["id"]
                self.assertNotIn("id",json.loads(a.status(other).body))
                with self.assertRaises(web.HTTPForbidden):
                    a.decide(other,code)
                self.assertEqual(a.decide(owner,code),app)
                with self.assertRaises(web.HTTPConflict):
                    a.decide(owner,code)

class TestLogin(unittest.IsolatedAsyncioTestCase):
    async def test_membership_and_replay(self):
        import json,tempfile,time
        from urllib.parse import urlsplit, parse_qs
        from pathlib import Path
        from types import SimpleNamespace
        from unittest.mock import AsyncMock
        from aiohttp import web
        i=hub.identity
        cfg=dict(client="demo",issuer="https://example.org",redirect="https://room.invalid/oidc/callback",
                 members={"1":dict(name="Owner",role="owner")})
        with tempfile.TemporaryDirectory() as tmp, patch.object(i,"config",Path(tmp)/"cfg"), patch.object(i,"database",Path(tmp)/"db"):
            i.config.write_text(json.dumps(cfg))
            for sub in ["2","1"]:
                start=i.start("room")
                args=parse_qs(urlsplit(json.loads(start.body)["url"]).query)
                self.assertEqual(args["code_challenge_method"],["S256"])
                req=SimpleNamespace(query={"state":args["state"][0],"code":"code"},cookies={})
                rooms={"room":time.monotonic()+30}
                with self.assertRaises(web.HTTPSeeOther) as bad:
                    await i.callback(req,rooms)
                self.assertIn("failed",bad.exception.location)
                req.cookies[i.flow_cookie]=start.cookies[i.flow_cookie].value
                with patch.object(i,"exchange",AsyncMock(return_value=sub)),self.assertRaises(web.HTTPSeeOther) as done:
                    await i.callback(req,rooms)
                if sub=="2":
                    self.assertIn("denied",done.exception.location)
                    continue
                req.cookies[i.cookie]=done.exception.cookies[i.cookie].value
                self.assertTrue(i.enrolled(req))
                with self.assertRaises(web.HTTPSeeOther) as replay:
                    await i.callback(req,rooms)
                self.assertIn("failed",replay.exception.location)
                i.signout(req)
                self.assertFalse(i.enrolled(req))

    async def test_household_preferences(self):
        import json, tempfile, time
        from pathlib import Path
        from types import SimpleNamespace
        i = hub.identity
        with tempfile.TemporaryDirectory() as tmp, patch.object(i,"config",Path(tmp)/"cfg"), patch.object(i,"database",Path(tmp)/"db"):
            i.config.write_text(json.dumps(dict(issuer="https://room.invalid",members={"a":{"role":"owner","name":"A"}},household=True)))
            db=i.connect()
            with db:
                for sub in ("a","b"):
                    db.execute("INSERT INTO profiles VALUES (?,?,?)",(sub,"https://room.invalid",sub))
                    db.execute("INSERT INTO devices VALUES (?,?,?)",(i.digest(sub),sub,time.time()+100))
            db.close()
            a,b=[SimpleNamespace(cookies={i.cookie:v}) for v in ("a","b")]
            self.assertTrue(i.enrolled(a))
            self.assertFalse(i.enrolled(b))
            i.sign_in_settings(a,"Amazon","owner@example.org")
            i.sign_in_settings(b,"Zitadel","member@example.org")
            self.assertEqual(hub.owner_login(a,"Prime"),{"amazon":"owner@example.org"})
            self.assertEqual(hub.owner_login(a,"AmazonMusic"),hub.owner_login(a,"Prime"))
            self.assertIsNone(hub.owner_login(b,"Games"))
            self.assertIsNone(hub.provider_hint(i.profile(b),"Prime"))
            self.assertEqual(hub.provider_hint(i.profile(b),"Music")["login"],"member@example.org")
            i.sign_in_settings(a,"Amazon","")
            self.assertIsNone(hub.owner_login(a,"Prime"))
            with self.assertRaises(hub.web.HTTPBadRequest):
                i.sign_in_settings(a,"Amazon","not an email")
            with self.assertRaises(hub.web.HTTPForbidden):
                i.sign_in_settings(SimpleNamespace(cookies={}))
            i.save_apps(a,'["Viki"]')
            self.assertEqual(i.profile(a)["hidden"],["Viki"])
            self.assertEqual(i.profile(b)["hidden"],[])
            i.save_apps(b,'["Music"]')
            self.assertEqual(i.profile(a)["hidden"],["Viki"])
            with self.assertRaises(hub.web.HTTPBadRequest):
                i.save_apps(a,'["unknown"]')


class TestChannelRotation(unittest.TestCase):
    def test_skip_exhausted_service(self):
        single={"title":"One","app":"Netflix"}
        second={"title":"Two","app":"Jellyfin"}
        third={"title":"Three","app":"Jellyfin"}
        pools={"Netflix":[single],"Jellyfin":[second,third]}
        played=[hub.channel_key(x) for x in (single,second)]
        self.assertEqual(hub.pick_channel(pools,played,"Jellyfin"),third)
        self.assertEqual(hub.pick_channel(pools,played+[hub.channel_key(third)],"Netflix"),single)
