"""Run from the repository root against a freshly built local demo binary."""
import io
import datetime
import http.client
import json
import os
import secrets
import tempfile
import time
from urllib.parse import urlsplit
import subprocess
import sys
from PIL import Image
import zxingcpp
from playwright.sync_api import sync_playwright, expect

token=secrets.token_urlsafe(32)
with tempfile.NamedTemporaryFile("w") as grants:
    json.dump([dict(token=token,rooms=["living"],permission="control",expires=(datetime.datetime.now(datetime.timezone.utc)+datetime.timedelta(minutes=5)).isoformat())],grants)
    grants.flush()
    demo=subprocess.Popen([sys.argv[1]],stdout=subprocess.PIPE,text=True,env={**os.environ,"SOFAHELM_GRANTS":grants.name,"SOFAHELM_MCP":"1"})
    try:
        url, key, living, bedroom = [demo.stdout.readline().split()[-1] for _ in range(4)]
        def call(path,payload=None):
            conn=http.client.HTTPConnection(urlsplit(url).netloc,timeout=4)
            headers={"Authorization":"Bearer "+token,"Content-Type":"application/json","Idempotency-Key":"from-browser-test"}
            conn.request("GET" if payload is None else "POST","/api/v1/"+path,None if payload is None else json.dumps(payload),headers)
            response=conn.getresponse()
            assert response.status==200,response.status
            result=json.loads(response.read())
            conn.close()
            return result
        with sync_playwright() as p:
            browser = getattr(p,sys.argv[2] if len(sys.argv)>2 else 'chromium').launch()
            tv = browser.new_page()
            phone = browser.new_page(viewport={"width":390,"height":844})
            def login(page):
                page.fill("#password",key)
                page.click("#login")
            tv.goto(url)
            login(tv)
            tv.fill("#code",living)
            tv.click("#pair")
            with tv.expect_popup() as popup:
                tv.click("#openTV")
            screen=popup.value
            expect(screen.locator("#app")).to_have_text("Home")
            screen.keyboard.press("ArrowRight")
            expect(screen.locator("#search")).to_have_attribute("aria-current","true")
            screen.keyboard.press("Enter")
            expect(tv.locator("#app")).to_have_text("Search")
            screen.keyboard.press("Escape")
            expect(screen.locator("#app")).to_have_text("Home")
            expect(screen.locator("#search")).to_have_attribute("aria-current","true")
            for _ in range(5):
                screen.keyboard.press("Enter")
                screen.keyboard.press("Escape")
                screen.evaluate("() => pending")
                expect(screen.locator("#app")).to_have_text("Home")
            payload=io.BytesIO()
            Image.new("RGB",(400,600),"orange").save(payload,format="PNG")
            uploads=[]
            screen.on("request",lambda r: uploads.append(r.url) if r.method=="POST" and b"PNG" in (r.post_data_buffer or b"") else None)
            screen.set_input_files("#file",[{"name":name,"mimeType":"image/png","buffer":payload.getvalue()} for name in ("a.png","b.png")])
            tv.click("#photos")
            expect(screen.locator("#picture")).to_be_visible()
            first=screen.get_attribute("#picture","src")
            screen.keyboard.press("Space")
            expect(screen.locator("#picture")).to_have_attribute("data-paused","true")
            screen.keyboard.press("ArrowRight")
            assert first != screen.get_attribute("#picture","src")
            screen.keyboard.press("ArrowLeft")
            assert first == screen.get_attribute("#picture","src")
            assert not uploads
            screen.keyboard.press("Home")
            expect(tv.locator("#app")).to_have_text("Home")
            tv.click("#photos")
            expect(tv.locator("#app")).to_have_text("Photos")
            tv.click("#home")
            tv.click("#search")
            tv.click("#show")
            def scan():
                png = tv.locator("#qr").screenshot()
                link = zxingcpp.read_barcode(Image.open(io.BytesIO(png))).text
                assert tv.locator("#local").get_attribute("href") == link[len(url):]
                assert link.startswith(url+"/#")
                phone.goto(link)
                return link
            link=scan()
            login(phone)
            expect(phone.locator("#entry")).to_be_visible()
            assert "#" not in phone.url
            phone.fill("#phrase","La reina de las lágrimas")
            phone.click("#send")
            expect(tv.locator("#display")).to_have_text("La reina de las lágrimas")
            expect(screen.locator("#display")).to_have_text("La reina de las lágrimas")
            observed=call("devices/tv-a/state")
            assert observed["app"]=="search" and "reina" not in json.dumps(observed)
            phone.goto(url+"/?again")
            phone.goto(link)
            expect(phone.locator("#notice")).to_contain_text("expired")
            tv.click("#show")
            phone.goto(url+"/?new")
            scan()
            expect(phone.locator("#entry")).to_be_visible()
            state=call("devices/tv-a/state")
            action={k:state[k] for k in ("epoch","room","generation","assignment","revision")}
            action.update(op="home",expires=int(time.time()*1000)+2000)
            assert call("devices/tv-a/commands",action)["status"]=="applied"
            assert call("commands/from-browser-test")["status"]=="applied"
            expect(screen.locator("#app")).to_have_text("Home")
            expect(phone.locator("#entry")).not_to_be_visible()
            expect(tv.locator("#display")).to_be_empty()
            tv.select_option("#room","bedroom")
            tv.fill("#code",bedroom)
            tv.click("#pair")
            expect(tv.locator("#app")).to_have_text("Home")
            assert phone.evaluate("document.documentElement.scrollWidth <= innerWidth")
            tv.select_option("#room","living")
            tv.click("#photos")
            expect(screen.locator("#picture")).to_be_visible()
            tv.context.set_offline(True)
            screen.keyboard.press("Home")
            expect(screen.locator("#picture")).to_be_hidden()
            expect(screen.locator("#offline")).to_be_visible()
            tv.context.set_offline(False)
            expect(screen.locator("#sync")).to_be_enabled(timeout=10000)
            expect(screen.locator("#picture")).to_be_hidden()
            screen.click("#sync")
            expect(tv.locator("#app")).to_have_text("Home")
            def cli(*args):
                result=subprocess.check_output([sys.executable,"scripts/remote.py",url,*args],env={**os.environ,"SOFAHELM_GRANTS":grants.name})
                return json.loads(result)
            for path in ["/livez","/readyz","/metrics"]:
                conn=http.client.HTTPConnection(urlsplit(url).netloc,timeout=4)
                conn.request("GET",path,headers={"Authorization":"Bearer "+token} if path=="/metrics" else {})
                response=conn.getresponse()
                data=response.read()
                conn.close()
                assert response.status==200 and b"bedroom" not in data
                if path=="/metrics":
                    assert b'sofahelm_agent_online{room="living"} 1' in data
            assert [d["device"] for d in cli()]==["tv-a"]
            assert cli("tv-a","photos")["status"]=="applied"
            expect(screen.locator("#picture")).to_be_visible()
            assert cli("tv-a","home")["status"]=="applied"
            expect(screen.locator("#app")).to_have_text("Home")
            def tool(name,args):
                conn=http.client.HTTPConnection(urlsplit(url).netloc,timeout=4)
                headers={"Authorization":"Bearer "+token,"Content-Type":"application/json","Accept":"application/json, text/event-stream","MCP-Protocol-Version":"2025-11-25"}
                conn.request("POST","/mcp",json.dumps({"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":name,"arguments":args}}),headers)
                response=conn.getresponse()
                data=json.loads(response.read())
                conn.close()
                assert response.status==200 and not data["result"].get("isError")
                return data["result"]["structuredContent"]
            state=tool("get_state",{"room":"living"})
            request={k:state[k] for k in ("epoch","room","generation","revision")}
            request["requestId"]="photos-1"
            assert tool("open_photos",request)["status"]=="applied"
            expect(screen.locator("#picture")).to_be_visible()
            screen.keyboard.press("Home")
            expect(tv.locator("#app")).to_have_text("Home")
            browser.close()
            print("Two-browser QR, replay, navigation, pairing and Unicode passed")
    finally:
        demo.terminate()
        demo.wait(timeout=5)
