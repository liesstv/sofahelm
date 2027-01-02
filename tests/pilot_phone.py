from playwright.sync_api import sync_playwright
import time

with sync_playwright() as pw:
    b = pw.chromium.launch()
    p = b.new_page(viewport={"width": 390, "height": 844}, is_mobile=True)
    events = []

    def route(r):
        if r.request.url.endswith("/pair"):
            return r.fulfill(json={"key": "second" if "/living/" in r.request.url else "test"})
        if r.request.url.endswith("/control"):
            a = r.request.post_data_json["action"]
            events.append(a)
            if a == "JellyfinSearch":
                assert r.request.post_data_json["text"] == "all man kind"
            if a == "FrameSettings":
                return r.fulfill(json={"media":"mixed","clock":True})
            if a == "SaveFrame":
                import json
                state=json.loads(r.request.post_data_json["text"])
                assert state["media"]=="videos" and state["clock"]
                return r.fulfill(json=state)
            if a == "Timeline":
                return r.fulfill(json=dict(stamp="video", position=121, duration=3600))
            if a == "SeekTo":
                assert r.request.post_data_json["text"] == "video:233"
            if a == "PrepareArchive":
                return r.fulfill(json={"confirmation": "mock"})
            if a == "Right":
                time.sleep(0.12)
            if a in ["JellyfinSearch", "Recent"]:
                return r.fulfill(
                    json={"items": [dict(app="Jellyfin", title="Demo", id="id")]}
                )
            return r.fulfill(status=204)
        r.fulfill(content_type="text/html", body=open("deploy/phone.html").read())

    p.route("**/*", route)
    p.goto("https://room.invalid/#test")
    p.click("#asGuest",timeout=3000)
    p.get_by_text("Paired for this session").wait_for(timeout=3000)
    p.get_by_role("button",name="Viki",exact=True).click(timeout=3000)
    for action in ("SubSpanish","SubEnglish"):
        p.click(f'[data-key="{action}"]',timeout=3000)
        p.wait_for_timeout(200)
        assert action in events
    p.click("#apps")
    p.click("#remote")
    assert p.inner_text("#apps") == "Home"
    assert not p.is_visible("#photoActions")
    p.evaluate(
        """()=>{const press=a=>document.querySelector('[data-key='+a+']').click();press('Right');setTimeout(()=>{for(let i=0;i<40;i++)press('Right');press('Left')},25)}"""
    )
    p.wait_for_timeout(600)
    assert "Heartbeat" in events
    assert events[-2:] == ["Right", "Left"] and events.count("Right") == 1
    p.click("#recent")
    p.locator("#results button").first.wait_for(timeout=3000)
    p.click("#apps")
    p.click("#preferences summary")
    p.select_option("#mediaMode","videos",timeout=3000)
    p.get_by_text("Frame settings saved",exact=True).wait_for(timeout=3000)
    p.click('[data-key="FullVideo"]')
    p.get_by_text("Playing from the beginning with sound.",exact=True).wait_for(timeout=3000)
    p.select_option("form select", "JellyfinSearch")
    p.fill("#q", "all man kind")
    p.click("#go")
    p.get_by_text("Jellyfin results", exact=True).wait_for(timeout=3000)
    print("recent and search passed")

    p.click("#remote")
    assert p.inner_text("#apps") == "Home"
    assert not p.is_visible("#photoActions")
    p.click('[data-key="SeekForward"]', delay=550)
    p.locator("#scrub").wait_for(timeout=3000)
    assert "SeekForward" not in events
    p.locator("#slider").fill("233")
    p.click("#jump")
    p.wait_for_timeout(100)
    assert events[-1] == "SeekTo"
    p.click('[data-key="SeekBack"]')
    p.wait_for_timeout(100)
    assert events[-1] == "SeekBack"
    p.click("#apps")
    p.once("dialog", lambda d: d.dismiss())
    p.click('[data-key="PrepareArchive"]')
    p.get_by_text("Canceled. Photo unchanged.").wait_for(timeout=3000)
    assert "ArchivePhoto" not in events
    p.once("dialog", lambda d: d.accept())
    p.click('[data-key="PrepareArchive"]')
    p.get_by_text("Archived in Immich").wait_for(timeout=3000)
    assert events.count("ArchivePhoto") == 1
    p.click('[data-key="FavoritePhoto"]')
    p.get_by_text("♥ Saved to Immich Favorites").wait_for(timeout=3000)
    print("scrub, skip, favorite, cancel and confirm passed")

    p.goto("https://room.invalid/living/#second")
    p.wait_for_function("sessionStorage.getItem('/livingsession') === 'second'", timeout=4000)
    assert p.evaluate("location.pathname") == "/living/"
    assert p.evaluate("sessionStorage.getItem('session')") == "test"
