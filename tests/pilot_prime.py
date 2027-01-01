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

with sync_playwright() as pw:
    browser = pw.chromium.launch()
    page = browser.new_page()
    page.add_init_script(path="deploy/prime/navigation.js")
    page.route("**/*",lambda r:r.fulfill(content_type="text/html",body="""
      <style>button{width:230px;height:64px;margin:8px}</style>
      <button>Watch trailer</button><button>Buy season</button><br>
      <button>Resume S6 E8</button><button>More ways to watch</button><br>
      <button aria-label="Included with Prime, Play S6 E1"></button>
      <button aria-label="Included with Prime, Play S6 E2"></button>
      <script>document.onclick=e=>window.clicked=e.target.ariaLabel||e.target.innerText</script>"""))
    page.goto("https://www.primevideo.com/detail/series")
    page.wait_for_selector("[data-sofa-play]")
    assert page.locator(":focus").inner_text()=="Resume S6 E8"
    page.keyboard.press("Enter")
    assert page.evaluate("window.clicked")=="Resume S6 E8"
    page.keyboard.press("ArrowDown")
    page.keyboard.press("ArrowRight")
    assert page.locator(":focus").get_attribute("aria-label").endswith("S6 E2")
    page.wait_for_timeout(1250)
    page.keyboard.press("Space")
    assert page.evaluate("window.clicked").endswith("S6 E2")
    browser.close()
