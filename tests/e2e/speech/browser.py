"""Synthetic microphone only. Pass controller executable, language and test WAV."""
import os
import subprocess
import sys
from playwright.sync_api import sync_playwright, expect

binary,language,wav=sys.argv[1:]
assert os.environ["SOFAHELM_MODEL"]
with subprocess.Popen([binary],stdout=subprocess.PIPE,text=True) as demo:
    try:
        url,key,code,_=[demo.stdout.readline().split()[-1] for _ in range(4)]
        with sync_playwright() as p:
            browser=p.chromium.launch(args=["--use-fake-device-for-media-stream",
                "--use-fake-ui-for-media-stream","--use-file-for-fake-audio-capture="+os.path.abspath(wav)])
            page=browser.new_context().new_page()
            page.add_init_script("""const get=navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices);
              navigator.mediaDevices.getUserMedia=async options=>{
                if(window.deny) throw new DOMException("denied","NotAllowedError");
                const stream=await get(options);window.track=stream.getAudioTracks()[0];
                if(window.delay) {document.body.dataset.pending="yes";await new Promise(resolve=>window.allow=resolve);}
                return stream;
              }""")
            page.goto(url)
            page.fill("#password",key);page.click("#login")
            page.fill("#code",code);page.click("#pair")
            page.click("#search");page.click("#show")
            expect(page.locator("#local")).to_be_visible()
            page.goto(url+page.get_attribute("#local","href"))
            page.select_option("#lang",language)
            page.evaluate("window.deny=true")
            page.click("#record")
            expect(page.locator("#voice")).to_contain_text("permission or type")
            page.evaluate("window.deny=false;window.delay=true")
            page.click("#record")
            expect(page.locator("body")).to_have_attribute("data-pending","yes")
            page.click("#abort")
            page.evaluate("window.delay=false;window.allow()")
            assert page.evaluate("track.readyState")=="ended"
            page.locator("#hold").hover()
            page.mouse.down()
            expect(page.locator("#voice")).to_contain_text("Recording")
            page.mouse.up()
            assert page.evaluate("track.readyState")=="ended"
            expect(page.locator("#abort")).to_be_hidden(timeout=21000)
            page.wait_for_timeout(250)
            page.click("#record")
            expect(page.locator("#voice")).to_contain_text("Recording")
            page.click("#abort")
            assert page.evaluate("track.readyState")=="ended"
            assert not page.input_value("#phrase")
            page.click("#record")
            expect(page.locator("#voice")).to_contain_text("Recording")
            page.wait_for_timeout(3300)
            page.click("#record")
            assert page.evaluate("track.readyState")=="ended"
            expect(page.locator("#voice")).to_contain_text("Review",timeout=21000)
            draft=page.input_value("#phrase")
            assert draft.strip()
            print("Synthetic fixture returned editable text",language)
            corrected="La reina de las lágrimas" if language=="es" else "Open the search window"
            page.fill("#phrase",corrected)
            page.click("#send")
            expect(page.locator("#display")).to_have_text(corrected)
            page.click("#show")
            expect(page.locator("#local")).to_be_visible()
            page.goto(url+page.get_attribute("#local","href"))
            page.click("#record")
            expect(page.locator("#voice")).to_contain_text("Recording")
            other=page.context.new_page()
            other.goto(url)
            other.click("#home")
            expect(page.locator("#entry")).not_to_be_visible()
            assert page.evaluate("track.readyState")=="ended"
            browser.close()
    finally:
        demo.terminate()
