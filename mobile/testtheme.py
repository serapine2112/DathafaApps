import logging
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch

from playwright.sync_api import expect, sync_playwright
from werkzeug.serving import make_server

from teamserver import create_app, manage_admin
from testlogsbrowser import ADMIN, ANDROID, IPHONE, ROOT, login, profile


TOGGLE = "button[data-theme-toggle]:visible"


def appearance(page, theme, *selectors):
    expect(page.locator("html")).to_have_attribute("data-theme", theme)
    surfaces(page, theme, *selectors)


def surfaces(page, theme, *selectors):
    for selector in selectors:
        surface = page.locator(selector)
        expect(surface).to_be_visible()

        rgb = surface.evaluate("""element => {
            while (element) {
                const rgba = getComputedStyle(element).backgroundColor.match(/[.0-9]+/g).map(Number);
                if (rgba.length === 3 || rgba[3] > .8) return rgba.slice(0, 3);
                element = element.parentElement;
            }
            return [255, 255, 255];
        }""")
        assert (sum(rgb) < 3 * 128) == (theme == "dark"), (selector, theme, rgb)


def fit(page, *widths):
    for width in widths:
        page.set_viewport_size({"width": width, "height": 860})
        toggle = page.locator(TOGGLE).first
        expect(toggle).to_be_visible()
        assert toggle.evaluate("""e => {
            const rect = e.getBoundingClientRect();
            return document.documentElement.scrollWidth <= innerWidth + 1 &&
                rect.left >= -1 && rect.right <= innerWidth + 1 &&
                !!(e.getAttribute('aria-label') || e.innerText.trim() || e.title);
        }"""), (page.url, width)


def scenario(page, name):
    def shot(label):
        page.screenshot(path=str(ROOT / ".venv" / f"theme-{label}-{name}.png"), full_page=True)

    toggle = page.locator(TOGGLE).first
    appearance(page, "dark", "#auth-gate", "#login-phone")
    fit(page, 320, 390, 768, 1280)
    shot("login")
    toggle.click()
    appearance(page, "light", "#auth-gate", "#login-phone")
    page.reload(wait_until="domcontentloaded")
    appearance(page, "light", "#login-phone")
    page.click("#download-link")
    appearance(page, "light", ".sheet")
    fit(page, 320, 390)
    toggle.click()
    appearance(page, "dark", ".sheet")
    page.click("#open-web")
    appearance(page, "dark", "#login-phone")
    login(page, ADMIN, "HP kandang")
    appearance(page, "dark", ".site-head", ".card.questions", "#screen-sick")
    fit(page, 320, 360, 768, 900, 961, 1024, 1100, 390)
    shot("phone")
    fit(page, 1280)
    shot("dark")
    page.fill("#coop", "01")
    page.fill("#screen-sick", "2")
    toggle.click()
    appearance(page, "light", ".site-head", ".card.questions", "#screen-sick")
    expect(page.locator("#screen-sick")).to_have_value("2")
    shot("light")
    toggle.click()
    appearance(page, "dark", ".card.questions")
    expect(page.locator("#coop")).to_have_value("01")
    page.emulate_media(media="print")
    surfaces(page, "light", "body")
    expect(page.locator(".site-head")).to_be_hidden()
    assert page.locator("body").evaluate("""e => {
        const [r,g,b] = getComputedStyle(e).color.match(/[0-9]+/g).map(Number);
        return r + g + b < 3 * 128;
    }"""), "Print text should remain dark on paper"
    page.emulate_media(media="screen")
    appearance(page, "dark", "body")
    print("PASS default dark, persisted choice, download, form values, widths and print", name)

    page.click("#submit")
    appearance(page, "dark", "#entry-dialog", "#entry-sick")
    page.click("#entry-save")
    expect(page.locator("#count-sick")).to_have_text("2")
    appearance(page, "dark", ".breakdown", ".records")
    shot("rekap")
    page.click("#library-nav")
    appearance(page, "dark", "#library .papers .card:first-child")
    page.click("#logs-nav")
    appearance(page, "dark", ".device-panel", ".history-panel")
    page.click("#mode-open")
    appearance(page, "dark", "#mode-dialog", "#device-label")
    page.click("#open-admin")
    appearance(page, "dark", "#admin-dialog", "#admin-search")
    page.click("#admin-close")
    page.click("#screen-nav")
    fit(page, 390)
    toggle.click()
    appearance(page, "light", ".card.questions")
    page.click("#mode-open")
    appearance(page, "light", "#mode-dialog")
    page.click("#logout")
    appearance(page, "light", "#login-phone")
    print("PASS dark forms, monthly report, library, log, admin dialogs and logout", name)


def main():
    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    with sync_playwright() as pw:
        for name in sys.argv[1:] or ["chromium", "webkit"]:
            with TemporaryDirectory() as tmp:
                folder = Path(tmp)
                with patch("accounts.getpass", return_value=ADMIN["password"]):
                    manage_admin(folder, "admin", "Admin Demo", ADMIN["phone"], ADMIN["username"])
                with make_server("127.0.0.1", 0, create_app(folder), threaded=True) as server:
                    thread = Thread(target=server.serve_forever, daemon=True)
                    thread.start()
                    try:
                        opts = {"channel": "chrome"} if name == "chromium" else {}
                        browser = getattr(pw, name).launch(**opts)
                        try:
                            errors = []
                            agent = ANDROID if name == "chromium" else IPHONE
                            page = profile(browser, "http://127.0.0.1:" + str(server.server_port), errors, agent)
                            scenario(page, name)
                            assert not errors, errors
                        finally:
                            browser.close()
                    finally:
                        server.shutdown()
                        thread.join()


if __name__ == "__main__":
    main()
