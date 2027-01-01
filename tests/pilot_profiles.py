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
                if action == "Identifiers":
                    return route.fulfill(json={"Amazon":"", "Zitadel":"member@example.org"})
                if action == "SaveIdentifier/Amazon":
                    return route.fulfill(json={"Amazon":route.request.post_data_json["text"]})
                if action == "AmazonMusic":
                    return route.fulfill(status=204,headers={"X-SofaHelm-Entry":"manual"})
                if action == "Cameras":
                    return route.fulfill(json=["Bell","Yard","Side","Gate","Drive"])
                if action == "Albums":
                    return route.fulfill(json={"albums": {"a"*32: {"name":"Autumn", "artist":"Sample"}}})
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
        assert p.evaluate("""() => {const tiles=document.querySelectorAll("main section button");return tiles[6].offsetWidth===tiles[7].offsetWidth && tiles[6].offsetTop===tiles[7].offsetTop}""")
        if name:
            assert not p.is_visible("#cameraOverview")
            p.click("#cameraPanel summary")
            p.wait_for_function("document.querySelectorAll('#cameraList button').length===6")
            assert p.evaluate("document.querySelector('#cameraList').lastElementChild.id")=="cameraOverview"
            assert p.locator("#cameraList button").count()==6
            with p.expect_request(lambda r: r.url.endswith("/control") and r.post_data_json["action"]=="ShowCamera") as req:
                p.click("#cameraOverview")
            assert req.value.post_data_json["text"]=="All cameras"
            p.click("#stopCamera")
            p.click("#logins summary")
            p.wait_for_function("document.querySelector('#emailZitadel').value==='member@example.org'")
            p.fill("#emailAmazon","test@example.org")
            p.click('[data-save-email="Amazon"]')
            p.get_by_text("Saved for your next sign-in.",exact=True).wait_for()
            p.get_by_role("button", name="Music", exact=True).click()
            p.click("#albums")
            p.fill("#albumFilter", "sample")
            with p.expect_request(lambda r: r.url.endswith("/control") and r.post_data_json["action"] == "PlayAlbum") as req:
                p.click("#recordList button")
            assert req.value.post_data_json["text"] == "a"*32
            p.click('[data-key="MusicFrame"]')
            assert p.is_visible("#musicTools")
        else:
            assert not p.is_visible("#cameraOverview")
            assert not p.is_visible("#logins")
            p.get_by_role("button",name="Amazon Music",exact=True).click()
            p.wait_for_function("document.querySelector('#manualEntry').open")
        p.close()
    browser.close()
