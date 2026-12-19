import json
import re
import subprocess
import sys
import threading
import time
from pathlib import Path
from urllib.request import ProxyHandler, Request, build_opener

root = Path(__file__).resolve().parents[1]
exe = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else root / "dist" / "DathafaApps" / "DathafaApps.exe"
http = build_opener(ProxyHandler({}))
process = subprocess.Popen([str(exe), "--uji"], cwd=exe.parent.parent,
                           stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                           creationflags=subprocess.CREATE_NO_WINDOW)
timeout = threading.Timer(240, process.kill)
timeout.start()
try:
    url = process.stdout.readline().decode("utf-8-sig").strip()
    assert re.fullmatch(r"http://127\.0\.0\.1:\d+/", url), url
    print("Aktif", url, flush=True)
    def fetch(path, content=None, mime="application/json"):
        req = Request(url + path, data=content, headers={"Content-Type": mime})
        with http.open(req, timeout=120) as response:
            return response.read()
    assert b"DathafaApps" in fetch("")
    assert b"Analisis kasus" in fetch("static/app.js")
    assert b"<svg" in fetch("static/chicken.svg")
    photo = fetch("contoh/ayam.jpg")
    body = (b'--ALTest\r\nContent-Disposition: form-data; name="foto"; filename="uji.jpg"\r\n'
            b'Content-Type: image/jpeg\r\n\r\n' + photo + b'\r\n--ALTest--\r\n')
    detection = json.loads(fetch("deteksi", body, "multipart/form-data; boundary=ALTest"))
    assert "scab" in {i["key"] for i in detection["items"]}
    print("YOLO", len(detection["items"]), flush=True)
    payload = {"token": detection["token"], "answers": {"cough": "yes", "fluid": "yes"}}
    report = json.loads(fetch("api/skrining", json.dumps(payload).encode()))
    assert report["llm"] and report["llm"].startswith("Qwen"), report
    assert {r["code"] for r in report["results"]} == {"IB", "KOR", "POX"}
    print(report["llm"], [r["code"] for r in report["results"]], flush=True)
finally:
    process.stdin.close()
    try:
        process.wait(timeout=12)
    except subprocess.TimeoutExpired:
        process.kill()
        raise
    finally:
        timeout.cancel()
assert process.returncode == 0
time.sleep(0.5)
try:
    fetch("")
except OSError:
    print("Lulus. Server ikut berhenti saat aplikasi ditutup.")
else:
    raise AssertionError("Server masih aktif.")
