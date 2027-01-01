"""Regional Prime home with overlapping link and button hit targets."""
from pathlib import Path
from playwright.sync_api import sync_playwright

with sync_playwright() as pw:
    browser = pw.chromium.launch()
    page = browser.new_page()
    page.add_init_script(path="deploy/prime/navigation.js")
    cards = "".join(f'<article><button></button><a href="/region/na/detail/{i}"></a></article>' for i in range(8))
    html = """<style>body{display:grid;grid-template-columns:repeat(4,280px);gap:24px}
    article{height:158px;position:relative}button,a{position:absolute;inset:0}a{opacity:0}</style>"""
    page.route("**/*",lambda r:r.fulfill(content_type="text/html",body=html+cards))
    page.goto("https://www.primevideo.com/region/na/")
    tile = page.locator("[data-sofa-title]")
    tile.wait_for(state="attached", timeout=5000)
    for key,index in [("",0),("ArrowRight",1),("ArrowRight",2),("ArrowRight",3),
                      ("ArrowDown",7),("ArrowLeft",6),("ArrowUp",2)]:
        if key:
            page.keyboard.press(key)
        assert tile.get_attribute("href")==f"/region/na/detail/{index}"
        assert page.locator("article:focus").count()==1
    page.keyboard.press("Enter")
    page.wait_for_url("**/detail/2")
    browser.close()
