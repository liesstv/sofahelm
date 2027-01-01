"""Exercise Amazon's two steps without contacting Amazon."""
from pathlib import Path
from playwright.sync_api import sync_playwright

helper = Path("deploy/prime/amazon.js").read_text()
with sync_playwright() as pw:
    browser = pw.chromium.launch()
    for email, expected in [("member@example.org", 1), ("", 0)]:
        page = browser.new_page()
        page.route("**/*", lambda r: r.fulfill(content_type="text/html", body="""
        <form action="/ap/signin" method="post">
          <input id="ap_email" name="email" type="email">
          <input id="continue" type="submit" value="Continue">
        </form>
        <script>
        window.count = 0
        document.querySelector('form').onsubmit = e => {
          e.preventDefault()
          document.body.innerHTML = '<button onclick="count+=100">Create a passkey</button>'
          setTimeout(()=>document.body.insertAdjacentHTML('beforeend',
            '<input id="continue" type="button" value="Sign in with a passkey" onclick="count++">'),300)
        }
        </script>"""))
        page.goto("https://www.amazon.com/ap/signin")
        page.evaluate("email=>{const expires=Date.now()+3000;" + helper + "}",email)
        page.wait_for_timeout(1100)
        assert page.evaluate("count") == expected
        page.close()
    browser.close()

with sync_playwright() as pw:
    browser=pw.chromium.launch()
    page=browser.new_page()
    page.route("**/*",lambda r:r.fulfill(content_type="text/html",body="""
    <button aria-label="Close" onclick="window.wrong=true"></button>
    <div role="dialog" aria-label="Payment"><button onclick="window.wrong=true">Close</button></div>
    <div id="outer" role="dialog"></div>"""))
    page.goto("https://music.amazon.com/")
    page.add_script_tag(path="deploy/prime/music.js")
    page.evaluate("""()=>document.querySelector('#outer').innerHTML=`
      <div role="dialog" aria-labelledby="offer" id="trial"><h2 id="offer">$0.00 for 3 Months</h2>
      <button onclick="window.wrong=true">Subscribe</button>
      <div role="button" aria-label="Close" onclick="this.parentElement.remove()">×</div></div>`""")
    page.wait_for_selector("#trial",state="detached",timeout=3000)
    assert not page.evaluate("Boolean(window.wrong)")
    assert page.locator("[role=dialog]").count()==2
    page.evaluate("""()=>document.body.insertAdjacentHTML('beforeend',`
      <div style="position:fixed;bottom:0;right:0"><button aria-label="Close" onclick="window.wrong=true">×</button></div>
      <div id="banner" style="position:fixed;bottom:0">$0.00 for 3 Months
      <button onclick="window.wrong=true">TRY IT FREE</button>
      <button aria-label="Close" onclick="this.parentElement.remove()">×</button></div>`)""")
    page.wait_for_selector("#banner",state="detached",timeout=3000)
    assert not page.evaluate("Boolean(window.wrong)")
    browser.close()
