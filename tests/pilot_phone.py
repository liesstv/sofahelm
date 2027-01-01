from playwright.sync_api import sync_playwright
import time

with sync_playwright() as pw:
    b = pw.chromium.launch()
    p = b.new_page(viewport={"width": 390, "height": 844}, is_mobile=True)
    events = []

    def route(r):
        if r.request.url.endswith("/pair"):
            return r.fulfill(json={"key": "test"})
        if r.request.url.endswith("/control"):
            a = r.request.post_data_json["action"]
            events.append(a)
            if a == "JellyfinSearch":
                assert r.request.post_data_json["text"] == "all man kind"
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
    p.get_by_text("Paired for this session").wait_for(timeout=3000)
    p.click("#remote")
    p.evaluate(
        """()=>{const press=a=>document.querySelector('[data-key='+a+']').click();press('Right');setTimeout(()=>{for(let i=0;i<40;i++)press('Right');press('Left')},25)}"""
    )
    p.wait_for_timeout(600)
    assert "Heartbeat" in events
    assert events[-2:] == ["Right", "Left"] and events.count("Right") == 1
    p.click("#recent")
    p.locator("#results button").first.wait_for(timeout=3000)
    p.click("#apps")
    p.select_option("select", "JellyfinSearch")
    p.fill("#q", "all man kind")
    p.click("#go")
    p.get_by_text("Jellyfin results", exact=True).wait_for(timeout=3000)
    print("recent and search passed")
