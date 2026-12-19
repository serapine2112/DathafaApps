import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.request import urlopen
import xlrd
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]
EXE = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "dist/DathafaApps/DathafaApps.exe"


def exercise(page, url):
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("dialog", lambda d: d.accept())
    page.set_default_timeout(14000)
    page.goto(url)
    assert "DathafaApps" in page.title()
    page.screenshot(path=str(ROOT / ".venv/new-home.png"), full_page=True)
    page.click("#flock-nav")
    page.wait_for_selector("#coop-empty:visible")
    page.click("#batch-open")
    expect(page.locator("#batch-prefix, #bird, #entry-bird")).to_have_count(0)
    page.fill("#batch-coop", "01")
    page.fill("#batch-count", "25")
    page.click("#batch-save")
    expect(page.locator("#count-healthy")).to_have_text("25")
    expect(page.locator("#bird-rows tr")).to_have_count(1)
    page.click("#screen-nav")
    page.fill("#coop", "01")
    page.fill("#screen-sick", "2")
    page.fill("#screen-dead", "1")
    page.locator('input[name="lethargy"][value="yes"]').check()
    page.click("#submit")
    page.wait_for_selector("#report:visible")
    assert "Tersimpan" in page.inner_text("#saved-message"), page.inner_text("#saved-message")
    with page.expect_download() as exported:
        page.click("#export")
    saved = json.loads(exported.value.path().read_text(encoding="utf-8"))
    assert saved["nomor_kandang"] == "01" and "kode_ayam" not in saved
    assert saved["jumlah_ayam"]["sick"] == 2 and saved["jumlah_ayam"]["dead"] == 1
    page.click("#view-month")
    expect(page.locator("#count-sick")).to_have_text("2")
    expect(page.locator("#count-dead")).to_have_text("1")
    expect(page.locator("#count-healthy")).to_have_text("22")
    expect(page.locator("#count-total")).to_have_text("25")
    page.click("#record-open")
    page.fill("#entry-coop", "01")
    page.fill("#entry-dead", "1")
    page.fill("#entry-dead_sick", "1")
    page.fill("#entry-note", "Pemeriksaan kedua")
    page.click("#entry-save")
    expect(page.locator("#count-dead")).to_have_text("2")
    expect(page.locator("#count-sick")).to_have_text("1")
    expect(page.locator("#count-healthy")).to_have_text("22")
    page.click("#record-open")
    page.fill("#entry-coop", "02")
    page.fill("#entry-healthy", "1")
    page.click("#entry-save")
    expect(page.locator("#count-total")).to_have_text("26")
    assert page.inner_text("#count-healthy") == "23"
    page.screenshot(path=str(ROOT / ".venv/rekap.png"), full_page=True)
    for width in (320, 375, 415, 768, 920, 1100, 1366):
        page.set_viewport_size({"width":width, "height":880})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
        if width == 375:
            page.screenshot(path=str(ROOT / ".venv/rekap-mobile.png"))
    page.select_option("#coop-filter", "01")
    expect(page.locator("#count-total")).to_have_text("25")
    with page.expect_download() as d:
        page.click("#xls")
    assert d.value.suggested_filename.endswith("-01.xls")
    book = xlrd.open_workbook(str(d.value.path()))
    assert book.sheet_names() == ["Ringkasan","Status ayam","Riwayat"]
    sheet = book.sheet_by_index(0)
    assert sheet.row_values(sheet.nrows - 1) == ["01", 22, 1, 2, 25, 2]
    history = book.sheet_by_name("Riwayat")
    assert "Kode ayam" not in history.row_values(3)
    assert history.row_values(4)[1:7] == ["01", 0, 0, 1, 1, 0]
    assert history.row_values(5)[1:7] == ["01", 0, 2, 1, 0, 0]
    page.fill("#query", "Pemeriksaan kedua")
    expect(page.locator("#bird-rows tr")).to_have_count(1)
    page.locator("#bird-rows button").first.click()
    page.fill("#entry-dead","0")
    page.fill("#entry-dead_sick","0")
    page.fill("#entry-recovered","1")
    page.click("#entry-save")
    expect(page.locator("#count-dead")).to_have_text("1")
    page.reload()
    expect(page.locator("#count-total")).to_have_text("26")
    assert not errors, errors


with tempfile.TemporaryDirectory() as temp, sync_playwright() as playwright:
    db = Path(temp) / "screen-test.sqlite3"
    env = dict(os.environ, DATHAFA_DB=str(db), LOCALAPPDATA=temp)
    browser = playwright.chromium.launch(channel="chrome", headless=True)
    try:
        for attempt in range(2):
            proc = subprocess.Popen([str(EXE.resolve()), "--uji"], env=env,
                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE)
            try:
                url = proc.stdout.readline().decode("utf-8-sig").strip()
                assert url.startswith("http://127.0.0.1:"), url
                if not attempt:
                    page = browser.new_page(viewport={"width":1366, "height":980})
                    exercise(page, url)
                    page.close()
                else:
                    result = json.loads(urlopen(url + "api/monthly", timeout=6).read())
                    assert result["totals"] == dict(healthy=24, sick=1, dead=1, total=26, ever_sick=2)
                    assert db.is_file()
            finally:
                proc.stdin.close()
                proc.wait(timeout=12)
    finally:
        browser.close()
print("Chrome, XLS, koreksi dan persistensi setelah membuka ulang EXE lulus.")
