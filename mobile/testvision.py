from pathlib import Path
import logging
import secrets
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch

from playwright.sync_api import expect, sync_playwright
from werkzeug.serving import make_server

from teamserver import create_app, manage_admin


def check(browser, url, password, name):
    page = browser.new_page(viewport={"width": 360, "height": 820}, is_mobile=True, has_touch=True)
    errors = []
    posts = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("request", lambda req: posts.append(req.url) if req.method == "POST" else None)
    page.goto(url, wait_until="domcontentloaded")
    page.fill("#login-phone", "081234509999")
    page.fill("#login-username", "review.test")
    page.fill("#login-password", password)
    page.click("#login-submit")
    expect(page.locator("#app-shell")).to_be_visible()
    posts.clear()
    page.click("#example")
    page.locator("#vision-review:not([hidden]), #status.error").first.wait_for(timeout=70000)
    assert page.is_visible("#vision-crop"), page.inner_text("#status")
    expect(page.locator("#detections")).to_contain_text("Keropeng")
    expect(page.locator("#vision-size")).to_contain_text("piksel")
    expect(page.locator("#vision-legend")).to_contain_text("peluang penyakit")
    assert not page.is_visible("#proof-option")
    assert page.evaluate("Object.values(answers()).every(value => value === '?')")
    for width in (320, 390, 768, 880, 1280):
        page.set_viewport_size({"width":width,"height":860})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+1"), width
    page.click("#submit")
    expect(page.locator("#summary")).to_contain_text("YOLO11n")
    page.click("#edit")
    page.click("#clear")
    assert not page.is_visible("#vision-review")
    assert not page.inner_text("#vision-label")
    assert page.evaluate("document.getElementById('vision-crop').width") == 1
    assert not posts, posts
    print("PASS on-device sample inference, responsive view, report and reset", name)

    photo = Path(__file__).resolve().parents[1] / 'contoh' / 'ayam.jpg'
    assert page.evaluate("""async () => {
      const file = new File(['1234'],'simulated.jpg',{type:'image/jpeg'});
      let attempts = 0;
      file.arrayBuffer = async () => {
        if (++attempts < 3) throw new DOMException('File not available yet','NotFoundError');
        return new Uint8Array([1,2,3,4]).buffer;
      };
      const blob = await photoSource(file,revision);
      return attempts === 3 && blob !== file && blob.size === 4 && blob.type === file.type;
    }""")
    for field in ['#file','#capture','#file']:
        page.set_input_files(field, photo)
        page.locator("#proof-option:not([hidden]), #status.error").first.wait_for(timeout=70000)
        assert page.is_visible("#vision-crop"), page.inner_text("#status")
        expect(page.locator("#attach-photo")).not_to_be_checked()
        page.click("#clear")
    page.set_input_files('#file',{'name':'invalid.jpg','mimeType':'image/jpeg','buffer':b'not an image'})
    expect(page.locator('#status')).to_contain_text('Foto tidak terbaca')
    assert not page.is_visible("#vision-review") and not page.is_visible("#proof-option")
    assert not posts, posts
    print("PASS repeated JPEG selection, camera file, malformed image, no uploads", name)


    page.evaluate("""() => {
      const image = document.createElement('canvas');
      image.width = image.height = 640;
      const context = image.getContext('2d');
      context.fillStyle = '#fff';
      context.fillRect(0,0,640,640);
      context.fillStyle = '#161616';
      context.fillRect(160,160,160,160);
      context.fillStyle = '#777';
      context.fillRect(400,400,120,120);
      const items = [
        {label:'A',score:.83,xyxy:[.25,.25,.5,.5]},
        {label:'B',score:.73,xyxy:[.625,.625,.8125,.8125]},
        {label:'C',score:.63,xyxy:[0,0,.03125,.03125]}];
      draw(items);
      frame = {image,items};
      reviewRegion(0);
    }""")
    expect(page.locator("#vision-index")).to_have_text("1 / 3")
    expect(page.locator("#vision-size")).to_contain_text("160 × 160")
    expect(page.locator("#vision-advice")).to_contain_text("cahaya")

    assert page.evaluate("Array.from($('vision-crop').getContext('2d').getImageData(0,0,1,1).data)") == [22,22,22,255]
    page.click("#vision-next")
    expect(page.locator("#vision-label")).to_contain_text("B")
    expect(page.locator("#vision-advice")).to_contain_text("fokus")
    page.click("#vision-next")
    for term in ("sorotan", "lebih dekat", "tepi"):
        expect(page.locator("#vision-advice")).to_contain_text(term)
    page.click("#vision-next")
    expect(page.locator("#vision-index")).to_have_text("1 / 3")
    page.click("#vision-prev")
    expect(page.locator("#vision-index")).to_have_text("3 / 3")
    page.evaluate("() => { frame.items = []; draw([]); reviewRegion(0); }")
    expect(page.locator("#vision-title")).to_have_text("Kualitas foto")
    expect(page.locator("#vision-nav")).to_be_hidden()
    expect(page.locator("#vision-crop")).to_be_hidden()
    expect(page.locator("#status")).to_contain_text("belum tentu sehat")
    page.click("#clear")
    assert not errors, errors
    print("PASS unannotated crop, exposure, low detail, small region, clipping and empty result", name)


def main():
    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    with sync_playwright() as pw, TemporaryDirectory() as work:
        folder = Path(work)
        password = secrets.token_urlsafe(18)
        with patch("accounts.getpass", return_value=password):
            manage_admin(folder, "admin", "Review Test", "081234509999", "review.test")
        app = create_app(folder)
        with make_server("127.0.0.1", 0, app, threaded=True) as server:
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                for name in sys.argv[1:] or ["chromium","webkit"]:
                    options = {"channel":"chrome"} if name == "chromium" else {}
                    browser = getattr(pw,name).launch(**options)
                    try:
                        check(browser, f"http://127.0.0.1:{server.server_port}/app-v3", password, name)
                    finally:
                        browser.close()
            finally:
                server.shutdown()
                thread.join()


if __name__ == "__main__":
    main()
