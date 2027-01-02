"""Private Protect adapter. No recording, audio, camera writes or network listener."""
import asyncio
import os
import hashlib
import http.client
import io
import json
from pathlib import Path
import ssl
import time
from urllib.parse import urlsplit, quote

from aiohttp import web


ALL="All cameras"


class View:
    def __init__(self, bell):
        self.bell = bell
        self.last = None
        self.name = ""
        self.until = 0
        self.ringing = False
        self.frame = b""
        self.updated = 0
        self.sequence = 0
        self.resume_until = 0
        self.tiles = {}

    def show(self, name, ring=False):
        if ring and self.name==ALL:
            self.resume_until=self.until
        elif not ring:
            self.resume_until=0
        self.tiles.clear()
        self.name = name
        self.ringing = ring
        self.until = time.monotonic() + (25 if ring else 300)
        self.frame = b""
        self.sequence += 1

    def observe(self, stamp):
        if not isinstance(stamp, int) or stamp <= 0:
            return
        if self.last is not None and stamp > self.last and abs(time.time()-stamp/1000) < 30:
            self.show(self.bell, True)
        self.last = max(stamp, self.last or 0)

    def active(self):
        if self.name and time.monotonic() >= self.until:
            resume=self.resume_until
            if self.ringing and resume>time.monotonic():
                self.show(ALL)
                self.until=resume
            else:
                self.show("")
        return self.name


class Protect:
    def __init__(self, cfg):
        self.cfg = cfg
        self.host = urlsplit(cfg["url"]).hostname
        self.headers = {}

    def request(self, path, login=False):
        # The console uses a private certificate. Pin the DER digest before sending any data.
        conn = http.client.HTTPSConnection(self.host, context=ssl._create_unverified_context(), timeout=5)
        try:
            conn.connect()
            if hashlib.sha256(conn.sock.getpeercert(True)).hexdigest() != self.cfg["pin"].lower():
                raise ValueError("Console certificate changed")
            if login:
                data=json.dumps({k:self.cfg[k] for k in ("username","password")})
                conn.request("POST","/api/auth/login",data,{"Content-Type":"application/json"})
            else:
                conn.request("GET","/proxy/protect/api"+path,headers=self.headers)
            response=conn.getresponse()
            if response.status == 401:
                self.headers={}
            if response.status != 200:
                raise OSError("Protect unavailable")
            if login:
                self.headers={"Cookie":"; ".join(v.split(";")[0] for v in response.headers.get_all("set-cookie",[])),
                              "x-csrf-token":response.getheader("x-csrf-token","")}
            return response.read(8*1024*1024)
        finally:
            conn.close()

    def inventory(self):
        if not self.headers:
            self.request("",True)
        cams=json.loads(self.request("/cameras"))
        return {c["name"]:c for c in cams if c.get("name") in self.cfg["names"]}

    def snapshot(self, camera):
        return self.request("/cameras/"+quote(camera["id"],safe="")+"/snapshot?ts="+str(int(time.time()*1000)))

    def stream(self, alias, view, seq, loop, name):
        import av
        av.logging.set_level(av.logging.PANIC)
        with av.open("rtsp://"+self.host+":7447/"+quote(alias,safe=""),timeout=6,
                     options={"rtsp_transport":"tcp","analyzeduration":"300000","probesize":"1000000"}) as source:
            last=0
            for frame in source.decode(video=0):
                if view.sequence != seq or time.monotonic()>=view.until:
                    return
                if time.monotonic()-last < .12:
                    continue
                last=time.monotonic()
                image=frame.to_image()
                image.thumbnail((960,720))
                out=io.BytesIO()
                image.save(out,"JPEG",quality=78)
                loop.call_soon_threadsafe(publish,view,seq,out.getvalue(),name)


def publish(view,seq,data,name=None):
    if view.sequence==seq and data.startswith(b"\xff\xd8"):
        if view.name==ALL and name:
            view.tiles[name]=(data,time.monotonic())
            return
        view.frame=data
        view.updated=time.monotonic()


def mosaic(names,frames):
    from PIL import Image,ImageDraw,ImageFont,ImageOps
    import math
    canvas=Image.new("RGB",(1536,864),"#091a22")
    draw=ImageDraw.Draw(canvas)
    try:
        font=ImageFont.truetype("DejaVuSans-Bold.ttf",30)
    except OSError:
        font=ImageFont.load_default(size=30)
    rows=math.ceil(math.sqrt(len(names)*.65))
    offset=0
    for row in range(rows):
        count=math.ceil((len(names)-offset)/(rows-row))
        width=canvas.width//count
        height=canvas.height//rows
        for col in range(count):
            name=names[offset]
            offset+=1
            x,y=col*width+5,row*height+5
            draw.rounded_rectangle((x,y,x+width-10,y+height-10),radius=12,fill="#122933")
            data,stamp=frames.get(name,(None,0))
            ready=False
            if data and time.monotonic()-stamp<5:
                try:
                    with Image.open(io.BytesIO(data)) as image:
                        tile=ImageOps.contain(image,(width-12,height-14))
                        canvas.paste(tile,(x+(width-10-tile.width)//2,y+(height-10-tile.height)//2))
                        ready=True
                except (ValueError,OSError):
                    pass
            if not ready:
                draw.text((x+width//2,y+height//2),"Waiting for feed",anchor="mm",font=font,fill="#bacad0")
            label=name[:22]
            draw.rounded_rectangle((x+12,y+12,x+68+int(draw.textlength(label,font=font)),y+66),radius=10,fill="#091a22")
            draw.ellipse((x+26,y+33,x+38,y+45),fill="#9bffe2" if ready else "#f1be71")
            draw.text((x+50,y+39),label,anchor="lm",font=font,fill="white")
    out=io.BytesIO()
    canvas.save(out,"JPEG",quality=80)
    return out.getvalue()


def build(cfg):
    view=View(cfg["bell"])
    api=Protect(cfg)
    cameras={}

    async def watch():
        while True:
            try:
                found=await asyncio.to_thread(api.inventory)
                cameras.update(found)
                view.observe(found[view.bell].get("lastRing"))
                await asyncio.sleep(2)
            except Exception:
                await asyncio.sleep(10 if api.headers else 60)

    async def capture(name):
        while True:
            camera=cameras.get(name) if view.active() in (name,ALL) else None
            seq=view.sequence
            if camera:
                try:
                    alias=next((ch.get("rtspAlias") for ch in camera.get("channels",[]) if ch.get("isRtspEnabled")),None)
                    if alias:
                        await asyncio.to_thread(api.stream,alias,view,seq,asyncio.get_running_loop(),name)
                    else:
                        publish(view,seq,await asyncio.to_thread(api.snapshot,camera),name)
                except Exception:
                    await asyncio.sleep(1)
            await asyncio.sleep(.85 if camera and view.name==ALL else .25)

    async def compose():
        while True:
            if view.active()==ALL:
                seq=view.sequence
                data=await asyncio.to_thread(mosaic,cfg["names"],dict(view.tiles))
                publish(view,seq,data)
            await asyncio.sleep(.25)

    async def command(request):
        name=await request.text()
        if name and name!=ALL and name not in cfg["names"]:
            raise web.HTTPBadRequest()
        view.show(name)
        return web.Response(status=204)

    async def image(request):
        name=view.active()
        if not name:
            return web.Response(status=204)
        fresh=time.monotonic()-view.updated<3
        return web.Response(body=view.frame if fresh else b"",content_type="image/jpeg",
            headers={"X-Camera":quote(name,safe=""),"X-Ring":str(int(view.ringing)),
                     "X-Remaining":str(max(0,int(view.until-time.monotonic()))) })

    async def listing(request):
        return web.json_response([name for name in cfg["names"] if name in cameras])

    async def workers(app):
        tasks=[asyncio.create_task(fn()) for fn in (watch,compose)]
        tasks.extend(asyncio.create_task(capture(name)) for name in cfg["names"])
        yield
        view.show("")
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks,return_exceptions=True)

    app=web.Application(client_max_size=256)
    app.router.add_get("/list",listing)
    app.router.add_get("/image",image)
    app.router.add_post("/show",command)
    app.cleanup_ctx.append(workers)
    return app


if __name__=="__main__":
    config=json.loads(Path("/etc/sofahelm-camera.json").read_text())
    web.run_app(build(config),path=os.environ.get("SOFAHELM_CAMERA_SOCKET", "/run/sofahelm-camera/view.sock"),access_log=None)
