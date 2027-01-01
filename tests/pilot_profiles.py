"""Run with Playwright Chromium from the repository root."""
from pathlib import Path
from playwright.sync_api import sync_playwright

with sync_playwright() as pw:
    browser = pw.chromium.launch()
    for name in ("", "Test member"):
        p = browser.new_page(viewport={"width": 390, "height": 844})
        p.set_default_timeout(3000)
        def respond(route):
            if route.request.url.endswith("/pair"):
                return route.fulfill(json={"key": "demo"})
            if route.request.url.endswith("/control"):
                action = route.request.post_data_json["action"]
                if action == "ApprovalStatus":
                    return route.fulfill(json=dict(member=name, enrolled=bool(name)))
                if action == "KidsCatalog":
                    return route.fulfill(json=dict(items=[]))
                return route.fulfill(status=204)
            route.fulfill(content_type="text/html", body=Path("deploy/phone.html").read_text())
        p.route("**/*", respond)
        p.goto("https://room.invalid/#pair")
        if name:
            p.get_by_text(name, exact=True).wait_for()
            assert not p.is_visible("#welcome")
            p.click("#kidsStart")
        else:
            p.click("#asKids")
        p.click("#gamesTab")
        assert p.is_visible("#romm")
        p.click("#showsTab")
        p.click("#browseTV")
        p.click('[data-kid="Right"]')
        p.click('[data-kid="Select"]')
        p.click("#kidsExit")
        if name:
            assert p.inner_text("#who") == name and not p.is_visible("#welcome")
        else:
            p.click("#asGuest")
        assert p.get_by_role("button", name="Music",exact=True).is_visible()
        assert p.get_by_role("button", name="Prime Video",exact=True).is_visible()
        assert p.get_by_role("button", name="Nebula",exact=True).is_visible()
        p.close()
    browser.close()
