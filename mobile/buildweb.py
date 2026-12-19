import hashlib
import json
from pathlib import Path
import re
import shutil
import sys
from flask import render_template
from pack import WEB_FILES

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
from app import app, MENTIONS, SIGNS, PAPERS, GUIDANCE

OUT = HERE / "www"
STATIC = OUT / "static"
WEB = HERE / "web"


def read(path):
    return path.read_text(encoding="utf-8")


def write(path, text):
    path.write_text(text, encoding="utf-8", newline="\n")


def once(source, old, new):
    if source.count(old) != 1:
        raise RuntimeError("Template berubah, periksa bagian " + old[:60])
    return source.replace(old, new)


def icons(html):
    from playwright.sync_api import sync_playwright
    logo = re.search(r'<svg viewBox="0 0 44 44".*?</svg>', html, re.S)[0]
    with sync_playwright() as session:
        browser = session.chromium.launch(channel="chrome")
        page = browser.new_page()
        page.set_content("<style>body{margin:0;background:#126351}svg{display:block}</style>" + logo)
        for n in (180, 192, 512):
            page.locator("svg").evaluate("(el,n) => el.style.cssText='width:'+n+'px;height:'+n+'px'", n)
            page.locator("svg").screenshot(path=str(STATIC / f"icon-{n}.png"))
        browser.close()


def adapt_screen(js):
    for name, body in [
        ("post", "  return screenRequest(url, payload);"),
        ("download", "  return Mobile.download(blob, report.data.case_id + ext);")
    ]:
        start = js.index("\n", js.index("function " + name + "("))
        end = js.index("\n}", start)
        js = js[:start] + "\n" + body + js[end:]
    js = once(js, "() => window.print()", "() => window.DathafaAndroid ? DathafaAndroid.printReport() : window.print()")
    js = once(js, "if (!navigator.share)", "if (window.DathafaAndroid) return DathafaAndroid.share(payload.text);\n  if (!navigator.share)")
    js = once(js, "    $('reset-dialog').showModal();", "    $('reset-dialog').returnValue = '';\n    $('reset-dialog').showModal();")
    js = once(js, "  video.hidden = true;\n  if (stream) $('freeze').hidden = false;",
              "  video.hidden = !stream;\n  video.classList.toggle('live-preview', !!stream);\n  if (stream) $('freeze').hidden = false;")
    js = js.replace("video.hidden = false;", "video.classList.remove('live-preview'); video.hidden = false;")
    js = once(js, "  const image = document.createElement('canvas');",
              "  if (!width || !height) throw Error('Menunggu gambar kamera…');\n  const image = document.createElement('canvas');")
    js = once(js, "Pencocokan langsung dengan pustaka lokal tanpa LLM.",
              "Pencocokan tanda dengan pustaka jurnal di HP. Foto dianalisis menggunakan YOLO saat tersedia.")
    js = once(js, "function showPage() {", """function showPage() {
  if (!Mobile.user || Mobile.user.must_change) return;
  const logs = AdminLogs.route();""")
    js = once(js, "$('screen').hidden = library || monthly;", "$('screen').hidden = library || monthly || logs;")
    js = once(js, "'aria-current', !library && !monthly", "'aria-current', !library && !monthly && !logs")
    js = once(js, "if ((library || monthly) && stream)", "if ((library || monthly || logs) && stream)")
    js = once(js, "report = {record, data, annotated:", "report = {record, data, references:{...papers}, annotated:")
    js = js.replace("papers[code]", "report.references[code]")
    js = once(js,"stream = frame = null;", "stream = frame = null;\n  Reports.selectPhoto(null);")
    js = once(js,"        frame = null;", "        frame = null;\n        Reports.selectPhoto(null);")
    js = once(js,"frame = {image, observed, example, ...data};",
              "frame = {image, observed, example, ...data};\n  Reports.selectPhoto(frame);")

    js = once(js,"await ledger.save(observed);", "report.receipt = await Reports.submit(observed);")
    js = once(js,"false, entry => {", "false, (entry,receipt) => {\n    report.receipt = receipt;")
    js = once(js,"report.saved ? 'Tersimpan di rekap bulanan.' :", "report.saved ? Reports.message(report.receipt) :")
    return js


def adapt_ledger(js):
    if js.count("await fetch(") != 2:
        raise RuntimeError("Periksa akses jaringan rekap")
    js = js.replace("await fetch(", "await Mobile.farmFetch(")
    js = once(js, "el('xls').removeAttribute('href');", "el('xls').removeAttribute('href');\n    el('xls').onclick = null;")
    js = once(js, "el('xls').href = '/api/monthly.xls?' + qs;", """el('xls').href = '#rekap';
      el('xls').onclick = event => {
        event.preventDefault();
        try { Mobile.exportXls(data); }
        catch (err) { feedback('Unduhan gagal. ' + err.message, true); }
      };""")
    js = once(js, "function openRecord(row = {}, correction = false, onSave = null, submission = false) {",
              """function openRecord(row = {}, correction = false, onSave = null, submission = false) {
    if ((correction || !submission) && Mobile.user?.role !== 'admin') return;
    const {carried, ...previous} = row;
    Reports.prepareDelete(correction ? previous : null, refresh);
    el('entry-day').disabled = submission;
    el('entry-save').textContent = submission ? 'Kirim laporan' : correction ? 'Simpan perubahan' : 'Simpan catatan';""")
    js = once(js, "edit = {id:correction", "edit = {previous,id:correction")
    js = once(js, "case_id:row.case_id || ''", "case_id:row.case_id || (submission ? Reports.caseId() : '')")
    js = once(js, "correction ? 'Koreksi catatan' : 'Catat kondisi'", "submission ? 'Kirim laporan' : correction ? 'Edit catatan' : 'Catat kondisi'")
    js = once(js,"    el('entry-day').value = row.date || defaultDay();", """    if (submission) el('entry-help').textContent = 'Periksa data sebelum mengirim. Laporan hari ini langsung masuk ke rekap. Hanya admin bisa mengeditnya.';
    el('entry-day').max = submission ? wib() : currentDay;
    el('entry-day').value = submission ? wib() : row.date || defaultDay();""")
    js = once(js, "await save(values,edit.id);", """if (edit.id) values.previous = edit.previous;
    const receipt = edit.submission ? await Reports.submit(values) : await save(values,edit.id);""")
    js = once(js, "if (edit.onSave) edit.onSave(values);", "if (edit.onSave) edit.onSave(values,receipt);")
    js = once(js, "showMonth(values.date, '', (edit.id ?", "showMonth(values.date, '', edit.submission ? Reports.message(receipt) : (edit.id ?")
    js = once(js, "el('batch-open').onclick = () => {","el('batch-open').onclick = () => {\n    if (Mobile.user?.role !== 'admin') return;")
    js = once(js, "data = result;", "data = result;\n      Reports.summary(data);")
    js = once(js, "const action = cell(row, '');", """const person = cell(row, item.reporter || 'Data lama');
      if (item.corrected_by) {
        const correction = document.createElement('small');
        correction.textContent = 'Dikoreksi oleh ' + item.corrected_by;
        person.append(correction);
      }
      Reports.link(note,item);
      if (Mobile.user?.role !== 'admin') continue;
      const action = cell(row, '');""")
    js = once(js, "const id = ++sequence;", "if (!Mobile.user || Mobile.user.must_change) return;\n    const id = ++sequence;")
    return js


def build():
    STATIC.mkdir(parents=True, exist_ok=True)
    for folder in ("ort", "sheetjs", "qr"):
        shutil.copytree(HERE / "vendor" / folder, STATIC / folder, dirs_exist_ok=True)
    for name in ["icons.svg", "chicken.svg", "flock.css", "style.css", "theme.js", "theme.css"]:
        shutil.copy2(ROOT / "static" / name, STATIC / name)
    for name in ["records.js", "reports.js", "drive.js", "vision.js", "device.js", "mobile.js", "screening.js", "mobile.css", "account.css", "account.js", "qr.js", "logs.js", "logs.css", "journal.css", "journal.js"]:
        shutil.copy2(WEB / name, STATIC / name)
    shutil.copy2(HERE / "assets/model.onnx", STATIC)
    (OUT / "contoh").mkdir(exist_ok=True)
    shutil.copy2(ROOT / "contoh/ayam.jpg", OUT / "contoh/ayam.jpg")
    with app.test_request_context("/"):
        html = render_template("index.html", today="2000-01-01", signs=SIGNS, papers=PAPERS,
                               guidance=GUIDANCE, has_llm=False)
    if not (STATIC / "icon-512.png").exists() or "--icons" in sys.argv:
        icons(html)
    write(OUT / "manifest.webmanifest", json.dumps({
        "name":"DathafaApps", "short_name":"DathafaApps", "display":"standalone",
        "start_url":"/", "scope":"/", "theme_color":"#101916", "background_color":"#101916",
        "lang":"id", "icons":[dict(src=f"/static/icon-{n}.png", sizes=f"{n}x{n}", type="image/png")
                            for n in (192,512)]
    }))
    scripts = ["knowledge", "ort/ort.wasm.min", "sheetjs/xlsx.full.min", "records", "vision", "screening", "device", "mobile", "reports", "qr/qrcode.min", "qr", "account", "logs", "drive"]
    meta = """<link rel="manifest" href="/manifest.webmanifest">
  <link rel="apple-touch-icon" href="/static/icon-180.png">
  <meta name="apple-mobile-web-app-capable" content="yes">
  <link rel="stylesheet" href="/static/mobile.css">
  <link rel="stylesheet" href="/static/account.css">
  <link rel="stylesheet" href="/static/journal.css">
  <link rel="stylesheet" href="/static/logs.css">
  """
    meta += "".join(f'<script src="/static/{s}.js" defer></script>\n  ' for s in scripts)
    html = once(html, ' data-desktop>', '>')
    html = once(html, '<meta charset="utf-8">', """<meta charset="utf-8">
  <meta http-equiv="Content-Security-Policy" content="default-src 'self'; script-src 'self' 'wasm-unsafe-eval'; worker-src 'self'; connect-src 'self' https: data: blob:; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; media-src 'self' blob:; frame-src 'none'; object-src 'none'; base-uri 'none'; form-action 'self'">""")
    html = once(html, '<script src="/static/flock.js"', meta + '<script src="/static/flock.js"')
    html = once(html, '</head>', '<script src="/static/journal.js" defer></script>\n</head>')
    html = once(html, '</nav>', '''<a href="#log" id="logs-nav" hidden aria-controls="logs-page"><svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M3 12a9 9 0 1 0 2.6-6.4L3 8m0-5v5h5m4-1v5l3 2"/></svg>Log</a></nav>''')
    html = once(html, '<footer>', read(WEB / "logs.html") + '\n  <footer>')
    html = once(html, '<header class="site-head">', read(WEB / "account.html") +
                '\n<div id="app-shell" hidden>\n<header class="site-head">')
    html = once(html, '</body>', read(WEB / "journal.html") + read(WEB / "reports.html") + '\n</div>\n</body>')
    html = once(html, '<th>Tindakan</th>', '<th>Pelapor</th><th id="actions-heading">Tindakan</th>')
    html = once(html, '<h2 id="entry-title">Catat kondisi</h2>', '''<div class="entry-heading">
      <h2 id="entry-title">Catat kondisi</h2>
      <button type="button" id="entry-delete" hidden aria-controls="delete-confirm">
        <svg viewBox="0 0 24 24" width="17" height="17" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
          <path d="M3 6h18M9 6V3h6v3M5 6l1 15h12l1-15M10 10v7m4-7v7"/>
        </svg>Hapus
      </button>
    </div>''')
    html = once(html, '<form id="entry">', '''<section id="delete-confirm" hidden aria-labelledby="delete-heading">
      <h2 id="delete-heading">Hapus catatan ini?</h2>
      <p id="delete-detail"></p>
      <p id="delete-effect"></p>
      <p id="delete-error" class="entry-error" role="alert"></p>
      <div class="pair">
        <button type="button" class="outline" id="delete-cancel">Batal</button>
        <button type="button" class="primary" id="delete-accept">Ya, hapus</button>
      </div>
    </section>
    <form id="entry">''')
    html = once(html, '<span class="local"><i></i> Pemrosesan lokal</span>',
                '<button type="button" id="mode-open" class="outline">Pribadi</button>')
    html = once(html, '<button id="new-case"', '<button aria-label="Kasus baru" title="Kasus baru" id="new-case"')
    html = once(html, '<p>Pantau kondisi ayam per kandang dan riwayat perubahannya.</p>', '')
    html = once(html, '<h1>Rekap bulanan</h1>', '<h1>Rekap bulanan</h1><p id="storage-note"></p><p id="access-note"></p><p id="proof-usage" hidden></p>')
    html = once(html, '<div id="detections"></div>', '''<div id="detections"></div>
            <label id="proof-option" hidden>
              <input type="checkbox" id="attach-photo">
              <span>Lampirkan bukti foto
                <small>Hanya kamu dan admin yang bisa melihat salinan ini di aplikasi. Salinan hingga 32 KB disimpan di Google Drive admin jika aktif, atau di server jika tidak aktif. Foto asli tetap di perangkat.</small>
              </span>
            </label>''')
    html = once(html, '<dialog id="reset-dialog">', read(WEB / "mode.html") + '\n<dialog id="reset-dialog">')
    html = once(html, 'href="/api/monthly.xls" download', 'download')
    html = once(html, 'Model visual Evet-Africa ↗</a>', '''Model visual Evet-Africa ↗</a>
      <p><a href="/static/LICENSE.txt" target="_blank" rel="noopener">Lisensi AGPL-3.0</a>
      <span id="source-link" hidden> · <a href="/source.zip" download>Unduh kode sumber</a></span></p>''')
    shutil.copy2(ROOT / "LICENSE", STATIC / "LICENSE.txt")

    html = re.sub(r'((?:src|href)=")/static/([^/"]+\.(?:css|js)")', r'\1/static/v3/\2', html)
    write(OUT / "index.html", html)
    knowledge = dict(mentions=MENTIONS, signs=SIGNS, papers=PAPERS, detector=json.loads(read(HERE / "assets/detector.json")))
    write(STATIC / "knowledge.js", "window.mobileKnowledge = " + json.dumps(knowledge) + ";\n")
    write(STATIC / "app.js", adapt_screen(read(ROOT / "static/app.js")))
    write(STATIC / "flock.js", adapt_ledger(read(ROOT / "static/flock.js")))
    digest = hashlib.sha256()
    assets = []
    large = {}
    for filename in sorted(WEB_FILES):
        if filename != "sw.js":
            f = OUT / filename
            path = "/" + filename
            assets.append(path)
            digest.update(path.encode())
            content = f.read_bytes()
            digest.update(content)
            if len(content) >= 256 * 1024:
                large[path] = hashlib.sha256(content).hexdigest()
    worker = read(WEB / "sw.js")
    digest.update(worker.encode())
    version = digest.hexdigest()[:16]
    write(OUT / "sw.js", f"const BUILD = '{version}', FILES = {json.dumps(assets)};\n"
          f"const LARGE = {json.dumps(large)};\n" + worker)
    print("Web", version, len(assets), "assets")


if __name__ == "__main__":
    build()
