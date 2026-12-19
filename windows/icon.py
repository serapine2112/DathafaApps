import re
import struct
from pathlib import Path

from playwright.sync_api import sync_playwright

here = Path(__file__).resolve().parent
template = (here.parent / "templates" / "index.html").read_text(encoding="utf-8")
logo = re.search(r'<svg viewBox="0 0 44 44".*?</svg>', template, re.S)[0]
sizes = [16, 24, 32, 48, 64, 128, 256]
with sync_playwright() as session:
    browser = session.chromium.launch(channel="chrome", headless=True)
    page = browser.new_page()
    page.set_content("<style>body{margin:0}svg{display:block}</style>" + logo)
    images = []
    for size in sizes:
        page.locator("svg").evaluate("(svg, n) => svg.style.cssText='width:'+n+'px;height:'+n+'px'", size)
        images.append(page.locator("svg").screenshot(omit_background=True))
    browser.close()

with (here / "DathafaApps.ico").open("wb") as file:
    file.write(struct.pack("<HHH", 0, 1, len(images)))
    offset = 6 + len(images) * 16
    for size, data in zip(sizes, images):
        file.write(struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(data), offset))
        offset += len(data)
    file.write(b"".join(images))
