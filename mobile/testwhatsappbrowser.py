from pathlib import Path
import sys
import logging
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch
from playwright.sync_api import sync_playwright, expect
from werkzeug.serving import make_server
from testlogsbrowser import login, profile, ADMIN, LAPTOP, ROOT
from teamserver import create_app, manage_admin
import whatsappalerts


def check(page, remote, name):
    login(page, ADMIN, LAPTOP)
    page.click("#mode-open")
    page.click("#open-admin")
    page.click("#admin-wa")
    expect(page.locator("#wa-state")).to_have_text("Belum terhubung")
    expect(page.locator("#wa-template")).to_contain_text("{{4}}")
    page.set_viewport_size(dict(width=1280,height=1180))
    page.fill("#wa-to","")
    page.screenshot(path=str(ROOT/".venv"/f"wa-config-{name}.png"))
    page.fill("#wa-to","081212345678")
    page.fill("#wa-sender","12345678901234")
    page.fill("#wa-token","simulated-token-only-123456")
    page.fill("#wa-password",ADMIN["password"])
    page.check("#wa-consent")
    page.click("#wa-save")
    expect(page.locator("#wa-state")).to_contain_text("5678")
    expect(page.locator("#wa-token")).to_have_value("")
    expect(page.locator("#wa-password")).to_have_value("")
    expect(page.locator("#wa-toggle")).to_be_hidden()
    remote.assert_not_called()
    page.click("#wa-test")
    expect(page.locator("#wa-toggle")).to_be_visible()
    page.click("#wa-toggle")
    expect(page.locator("#wa-state")).to_contain_text("Aktif")
    page.click("#wa-close")
    page.click("#admin-close")
    page.fill("#coop","01")
    page.fill("#screen-sick","2")
    page.fill("#screen-dead","1")
    page.fill("#note","Pengamatan pagi")
    page.screenshot(path=str(ROOT/".venv"/f"group-report-{name}.png"),full_page=True)
    page.click("#submit")
    expect(page.locator("#entry-dialog")).to_be_visible()
    page.click("#entry-save")
    expect(page.locator("#count-total")).to_have_text("3")
    assert remote.call_count == 2
    assert remote.call_args.args[1][3]=="sakit baru 2, mati 1"
    page.click("#mode-open")
    page.click("#open-admin")
    page.click("#admin-wa")
    expect(page.locator("#wa-events")).to_contain_text("Kandang 01")
    expect(page.locator("#wa-events")).to_contain_text("sakit baru 2, mati 1")
    for width in [320,375,768,1280]:
        page.set_viewport_size(dict(width=width,height=840))
        assert page.locator("#wa-dialog").evaluate("e=>e.scrollWidth <= e.clientWidth+1"),width
    page.screenshot(path=str(ROOT/".venv"/f"wa-enabled-{name}.png"))
    page.click("#wa-toggle")
    expect(page.locator("#wa-state")).to_contain_text("Belum aktif")
    page.click("#wa-close")
    page.click("#admin-close")
    assert page.evaluate("!JSON.stringify([localStorage,sessionStorage]).includes('simulated-token-only')")
    print("PASS primary settings, test, activation, combined report, status and pause",name)


if __name__ == "__main__":
    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    with sync_playwright() as pw:
        for name in sys.argv[1:] or ["chromium","webkit"]:
            with TemporaryDirectory() as temp, patch.object(whatsappalerts,"send",
                    return_value=("accepted",whatsappalerts.ACCEPTED)) as remote:
                folder=Path(temp)
                with patch("accounts.getpass",return_value=ADMIN["password"]):
                    manage_admin(folder,"admin","Admin Demo",ADMIN["phone"],ADMIN["username"])
                with make_server("127.0.0.1",0,create_app(folder),threaded=True) as server:
                    thread = Thread(target=server.serve_forever,daemon=True)
                    thread.start()
                    try:
                        opts = {"channel":"chrome"} if name=="chromium" else {}
                        browser = getattr(pw,name).launch(**opts)
                        errors=[]
                        try:
                            page=profile(browser,"http://127.0.0.1:"+str(server.server_port),errors)
                            check(page,remote,name)
                            assert not errors,errors
                        finally:
                            browser.close()
                    finally:
                        server.shutdown()
                        thread.join()
