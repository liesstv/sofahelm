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
