import json
import sys
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright
from werkzeug.serving import make_server

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app import app, language


def run(browser, url):
    page = browser.new_page(viewport={"width": 1366, "height": 1060})
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.set_default_timeout(60000)
    page.goto(url)
    page.screenshot(path=str(ROOT / ".venv/home.png"), full_page=True)
    page.click("#library-nav")
    assert page.locator(".papers article").count() == 4
    page.click("#screen-nav")
    page.click("#submit")
    page.wait_for_selector("#form-error:visible")
    page.click("#example")
    page.wait_for_selector("#detections span")
    assert "Keropeng" in page.inner_text("#detections")
    assert page.locator("#bird, #entry-bird, #batch-prefix").count() == 0
    page.fill("#coop", "01")
    page.fill("#note", "Ayam sering bersin dan matanya berair sejak kemarin.")
    page.click("#suggest")
    page.wait_for_selector("#suggestions button")
    assert page.locator("#suggestions button").count() == 2
    for _ in range(2):
        page.locator("#suggestions button").first.click()
    page.click("#submit")
    page.wait_for_selector("#report:visible")
    assert page.locator("#matches article").count() == 3
    if language.installed():
        assert "Qwen" in page.inner_text("#method")
    print(page.inner_text("#matches"), flush=True)
    page.screenshot(path=str(ROOT / ".venv/report.png"), full_page=True)
    with page.expect_download() as event:
        page.click("#export")
    record = json.loads(event.value.path().read_text(encoding="utf-8"))
    assert record["nomor_kandang"] == "01" and record["contoh"]
    assert "kode_ayam" not in record
    assert record["foto"].startswith("data:image/jpeg;base64,")
    assert not {"results", "urgency", "status", "llm", "token"}.intersection(record)
    page.click("#edit")
    page.click("#clear")
    page.locator('input[name="breath"][value="yes"]').check()
    page.click("#submit")
    page.wait_for_selector("#decision.urgent")
    assert page.locator("#report-photo").is_hidden()
    page.click("#new-case")
    page.click('button[value="reset"]')
    assert not page.input_value("#note") and page.inner_text("#progress").startswith("0 /")
    for width in [320, 375, 412, 768, 900, 1024]:
        page.set_viewport_size({"width": width, "height": 820})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
        if width == 375:
            page.screenshot(path=str(ROOT / ".venv/mobile.png"), full_page=True)
    page.set_input_files("#file", ROOT / "contoh/ayam.jpg")
    page.wait_for_selector("#detections span")
    page.click("#submit")
    page.wait_for_selector("#report:visible")
    assert page.locator("#matches article").count() == 1
    assert "Cacar" in page.inner_text("#matches")
    if language.installed():
        assert "Qwen" in page.inner_text("#method")
    page.click("#edit")
    page.evaluate("""async () => {
        const photo = new Image();
        photo.src = '/contoh/ayam.jpg';
        await photo.decode();
        const canvas = document.createElement('canvas');
        canvas.width = photo.width;
        canvas.height = photo.height;
        const draw = () => canvas.getContext('2d').drawImage(photo, 0, 0);
        draw();
        window.simulated = canvas.captureStream(5);
        window.timer = setInterval(draw, 200);
        navigator.mediaDevices.getUserMedia = async () => window.simulated;
    }""")
    page.click("#live")
    page.wait_for_selector("#freeze:visible")
    page.click("#freeze")
    assert page.evaluate("() => { clearInterval(window.timer); return !window.simulated.active }")
    assert page.is_enabled("#submit") and page.is_visible("#preview")
    assert not errors, errors
    print("Uji Chrome lulus.", flush=True)


if __name__ == "__main__":
    server = make_server("127.0.0.1", 0, app, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        with sync_playwright() as playwright:
            chrome = playwright.chromium.launch(channel="chrome", headless=True)
            try:
                run(chrome, f"http://127.0.0.1:{server.server_port}")
            finally:
                chrome.close()
    finally:
        server.shutdown()
        server.server_close()
