"""Test Nebula navigation without an account or network access."""
from playwright.sync_api import sync_playwright

with sync_playwright() as pw:
    browser=pw.chromium.launch()
    for columns in (3,4):
        p=browser.new_page(viewport={"width":1280,"height":720})
        p.add_init_script(path="deploy/nebula/tiles.js")
        cards="".join(f'<div><a href="/videos/item-{i}" class="tile"></a><a href="/videos/item-{i}">Title</a></div>' for i in range(8))
        html=f"""<style>main{{display:grid;grid-template-columns:repeat({columns},1fr)}}
        a{{display:block;height:32px}}.tile{{height:160px}}</style>
        <a href="/creator">Banner</a><main>{cards}</main>"""
        p.route("**/*",lambda r:r.fulfill(content_type="text/html",body=html))
        p.goto("https://nebula.tv/featured")
        p.wait_for_selector("[data-sofa-video]",timeout=3000)
        for key,idx in [("ArrowRight",1),("ArrowDown",columns+1),("ArrowLeft",columns),("ArrowUp",0)]:
            p.keyboard.press(key)
            assert p.locator(".tile:focus").get_attribute("href")==f"/videos/item-{idx}"
        p.keyboard.press("Enter")
        p.wait_for_url("**/videos/item-0",timeout=3000)
        p.close()
    browser.close()
