import logging
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch
from urllib.parse import parse_qs, urlencode, urlsplit

from playwright.sync_api import expect, sync_playwright
from werkzeug.serving import make_server

import driveclient
from teamserver import create_app, manage_admin
from testlogsbrowser import ADMIN, IPHONE, LAPTOP, login, profile


CLIENT = "123-demo.apps.googleusercontent.com"
SECRET = "simulated-client-secret"
REFRESH = "simulated-refresh-token"


def consent(client_id, redirect_uri, state):
    assert client_id == CLIENT and state
    assert urlsplit(redirect_uri).hostname == "127.0.0.1"
    return "https://consent.invalid/approve?" + urlencode({"redirect_uri":redirect_uri, "state":state})


def approve(route):
    args = parse_qs(urlsplit(route.request.url).query)
    dest = args["redirect_uri"][0] + "?" + urlencode({"code":"fake", "state":args["state"][0]})
    route.fulfill(content_type="text/html",body=f'<a id="approve" href="{dest}">Izinkan</a>')


def open_drive(page):
    page.click("#mode-open")
    page.click("#open-admin")
    page.click("#admin-drive")
    expect(page.locator("#drive-dialog")).to_be_visible()


def check_width(page):
    dialog = page.locator("#drive-dialog")
    for width in (320, 375, 768, 1280, 390):
        page.set_viewport_size({"width": width, "height": 840})
        assert dialog.evaluate("""e => {
            const bounds = e.getBoundingClientRect();
            return bounds.left >= -1 && bounds.right <= innerWidth + 1 &&
                   e.scrollWidth <= e.clientWidth + 1 &&
                   document.documentElement.scrollWidth <= innerWidth + 1;
        }"""), width


def scenario(page):
    page.route("https://consent.invalid/approve**", approve)
    login(page, ADMIN, LAPTOP)
    open_drive(page)
    page.fill("#drive-client", CLIENT)
    page.fill("#drive-secret", SECRET)
    page.fill("#drive-password", ADMIN["password"])
    check_width(page)
    page.click("#drive-connect")
    page.click("#approve")
    expect(page.locator("#drive-result")).to_have_text("Google Drive terhubung.")
    assert len(page.context.pages) == 1
    page.click("a#drive-return")
    expect(page).to_have_url(re.compile(r"/app-v3(?:[?#].*)?$"))
    expect(page.locator("#app-shell")).to_be_visible()
    open_drive(page)
    toggle = page.locator("#drive-toggle")
    expect(toggle).to_have_text("Jeda unggahan")
    check_width(page)
    toggle.click()
    expect(toggle).to_have_text("Aktifkan unggahan")
    stored = page.evaluate("JSON.stringify([localStorage, sessionStorage])")
    assert all(value not in stored for value in (SECRET, REFRESH, ADMIN["password"]))


def run(browser, name):
    with (
        TemporaryDirectory() as temp,
        patch.object(driveclient, "auth_url", side_effect=consent) as authorize,
        patch.object(driveclient, "exchange", return_value=REFRESH) as exchange,
        patch.object(driveclient, "folder", return_value="fakefolder1234") as folder,
        patch.object(driveclient, "build_opener", side_effect=AssertionError("Akses Google tidak diizinkan")) as remote,
    ):
        root = Path(temp)
        with patch("accounts.getpass", return_value=ADMIN["password"]):
            manage_admin(root, "admin", "Admin Demo", ADMIN["phone"], ADMIN["username"])
        with make_server("127.0.0.1", 0, create_app(root), threaded=True) as server:
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                errors = []
                agent = IPHONE if name == "webkit" else None
                page = profile(browser, f"http://127.0.0.1:{server.server_port}", errors, agent)
                scenario(page)
                assert not errors, errors
                authorize.assert_called_once()
                exchange.assert_called_once()
                folder.assert_called()
                remote.assert_not_called()
            finally:
                server.shutdown()
                thread.join()


if __name__ == "__main__":
    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    with sync_playwright() as playwright:
        for name in sys.argv[1:] or ["chromium", "webkit"]:
            options = {"channel": "chrome"} if name == "chromium" else {}
            browser = getattr(playwright, name).launch(**options)
            try:
                run(browser, name)
                print("PASS Google Drive, koneksi admin, kembali ke aplikasi, tampilan HP dan jeda", name)
            finally:
                browser.close()
