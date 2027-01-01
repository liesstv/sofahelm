"""Run in the deployment directory with python3 -m unittest test_hub."""
import unittest
from unittest.mock import patch
from aiohttp.test_utils import AioHTTPTestCase

with patch("pathlib.Path.read_text", return_value="x" * 64):
    import hub


class TestHub(AioHTTPTestCase):
    async def get_application(self):
        return hub.app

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
