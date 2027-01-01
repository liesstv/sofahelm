from playwright.sync_api import sync_playwright

with sync_playwright() as pw:
    b = pw.chromium.launch()
    for guest in (False, True):
        p = b.new_page(
            viewport={"width": 844, "height": 390}, is_mobile=True, has_touch=True
        )
        events = []
        sockets = []

        def route(r):
            if r.request.url.endswith(("/join", "/pair")):
                return r.fulfill(json={"key": "test"})
            if r.request.url.endswith("/control"):
                return r.fulfill(status=204)
            r.fulfill(content_type="text/html", body=open("deploy/phone.html").read())

        def pad(ws):
            sockets.append(ws)
            def msg(data):
                if data == "test":
                    ws.send('{"slot":2}')
                else:
                    events.append(int(data))

            ws.on_message(msg)

        p.route("**/*", route)
        p.route_web_socket("**/gamepad", pad)
        p.goto("https://room.invalid/#" + ("play-demo" if guest else "demo"))
        if not guest:
            p.click("#asGuest",timeout=3000)
            p.get_by_role("button", name="Games", exact=True).click(timeout=3000)
            p.click("#usePad", timeout=3000)
        else:
            assert not p.locator("nav").is_visible()
        p.get_by_text("Player 2  ·  Connected").wait_for(timeout=3000)

        p.locator('[data-bit="0"]').tap(timeout=2000)
        p.wait_for_timeout(200)
        assert 1 in events and events[-1] == 0
        sockets[0].close()
        p.get_by_text("Reconnecting…").wait_for(timeout=2000)
        p.get_by_text("Player 2  ·  Connected").wait_for(timeout=3000)
        assert len(sockets)==2
        p.locator('[data-bit="1"]').tap(timeout=2000)
        p.wait_for_timeout(100)
        assert 2 in events and events[-1]==0
        for w, h in [(844, 390), (390, 844), (640, 320), (320, 568)]:
            p.set_viewport_size(dict(width=w, height=h))
            assert p.locator("#gamepad").evaluate(
                "(d)=>d.scrollHeight<=d.clientHeight && d.scrollWidth<=d.clientWidth"
            )
        p.go_back()
        p.locator("#gamepad").wait_for(state="hidden",timeout=3000)
        if not guest:
            assert p.is_visible("#devices") and p.is_visible('[data-key="InvitePlayer"]')
            assert p.evaluate("sessionStorage.getItem('session')") == "test"
            p.click("#usePad",timeout=3000)
            p.click("#leavePad",timeout=3000)
            p.locator("#devices").wait_for(timeout=3000)
        else:
            assert not p.is_visible("#devices")
        p.close()
