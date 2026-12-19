import os
import re
import secrets
from datetime import datetime
from pathlib import Path
from threading import Lock

from flask import Flask, jsonify, render_template, request, send_file
from itsdangerous import BadData, URLSafeTimedSerializer
from PIL import Image, ImageOps, ImageStat, UnidentifiedImageError

import language
from flock import flock, today
from evidence import DETECTOR, GUIDANCE, PAPERS, RESEARCH_PAPERS, SIGNS, lookup

ROOT = Path(__file__).resolve().parent
app = Flask(__name__)
app.jinja_env.globals["research_papers"] = RESEARCH_PAPERS
app.register_blueprint(flock)
app.config["FLOCK_DB"] = os.getenv("DATHAFA_DB")
app.config["MAX_CONTENT_LENGTH"] = 8 * 1024 * 1024
signer = URLSafeTimedSerializer(secrets.token_bytes(32), salt="hasil-foto")
lock = Lock()
model = None


def predict(rgb):
    global model
    with lock:
        if model is None:
            from ultralytics import YOLO
            detector = YOLO(ROOT / "model.pt")
            if not set(DETECTOR).issubset(detector.names.values()):
                raise RuntimeError("Checkpoint tidak sesuai dengan lima kelas tanda luar.")
            model = detector
        ids = [i for i, name in model.names.items() if name in DETECTOR]
        result = model.predict(rgb, imgsz=640, conf=0.35, classes=ids,
                               device="cpu", verbose=False)[0]
        items = []
        for box in result.boxes:
            key = DETECTOR[result.names[int(box.cls.item())]]
            items.append(dict(key=key, label=SIGNS[key], score=round(box.conf.item(), 3),
                              xyxy=box.xyxyn[0].tolist()))
        return items


def photo_problem(rgb):
    if min(rgb.size) < 160:
        return "Resolusi terlalu rendah."
    gray = rgb.convert("L")
    gray.thumbnail((512, 512))
    stats = ImageStat.Stat(gray)
    if stats.mean[0] < 27 or stats.mean[0] > 237:
        return "Pencahayaan terlalu gelap atau terang."
    import cv2
    import numpy as np
    if stats.stddev[0] < 8 or cv2.Laplacian(np.asarray(gray), cv2.CV_64F).var() < 12:
        return "Gambar kurang tajam atau minim detail."
    return None


@app.get("/")
def home():
    return render_template("index.html", today=today(), signs=SIGNS, papers=PAPERS, guidance=GUIDANCE,
                           has_llm=language.installed(), model_name=language.MODEL_NAME)


@app.get("/contoh/ayam.jpg")
def example():
    return send_file(ROOT / "contoh" / "ayam.jpg")


@app.errorhandler(413)
def too_large(_):
    return jsonify(error="Ukuran permintaan maksimal 8 MB."), 413


@app.post("/deteksi")
def detect():
    photo = request.files.get("foto")
    if photo is None:
        return jsonify(error="Pilih foto ayam terlebih dahulu."), 400
    try:
        with Image.open(photo.stream, formats=["JPEG", "PNG", "WEBP"]) as src:
            if src.width * src.height > 24_000_000:
                return jsonify(error="Gunakan gambar hingga 24 megapiksel."), 400
            rgb = ImageOps.exif_transpose(src).convert("RGB")
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        return jsonify(error="Foto tidak terbaca. Gunakan JPEG, PNG, atau WebP."), 400
    problem = photo_problem(rgb)
    if problem:
        return jsonify(error=problem + " Ambil ulang foto dengan cahaya merata dan fokus pada ayam."), 422
    try:
        items = predict(rgb)
    except Exception:
        app.logger.exception("Detektor tidak dapat dijalankan")
        return jsonify(error="Deteksi gagal. Periksa model.pt dan instalasi YOLO di laptop."), 503
    return jsonify(items=items, token=signer.dumps(sorted({i["key"] for i in items})))


MENTIONS = {
    "face": r"(wajah|muka|pipi|mata)\w* (?:tampak )?bengkak|bengkak (?:di )?(wajah|muka|pipi|mata)",
    "fluid": r"(mata|hidung)\w* (berair|berlendir|meler|mengeluarkan cairan)|pilek|ingus",
    "cough": r"batuk|bersin",
    "breath": r"sesak|megap.megap|(?:sulit|susah|kesulitan) berna[pf]as|na[pf]as\w* (berat|susah)",
    "scab": r"keropeng|koreng",
    "nodule": r"bintil|bentol|kutil",
    "neck": r"leher\w* (terpuntir|terpelintir|memutar|miring|bengkok)",
    "paralysis": r"lumpuh|kelumpuhan",
    "appetite": r"(tidak|gak|nggak|kurang|malas) (?:mau )?makan|nafsu makan\w* (turun|berkurang|menurun)",
    "lethargy": r"lesu|lemas|loyo",
}


@app.post("/api/saran")
def suggest():
    data = request.get_json(silent=True)
    note = data.get("note") if isinstance(data, dict) else None
    if not isinstance(note, str) or not 3 <= len(note.strip()) <= 600:
        return jsonify(error="Isi catatan antara 3 dan 600 karakter."), 400
    keys = []
    for key, pattern in MENTIONS.items():
        for match in re.finditer(r"\b(?:" + pattern + r")\b", note, re.I):
            if not re.search(r"\b(tidak|tanpa|belum|bukan|gak|nggak) (?:ada |terlihat )?$",
                             note[:match.start()], re.I):
                keys.append(key)
                break
    return jsonify(keys=keys)


def describe(matches, visual, answers):
    sentences = []
    for source, keys in (
        ("Foto menunjukkan pola yang menyerupai", [k for k in matches if k in visual and answers.get(k) != "yes"]),
        ("Pengamat juga melihat tanda yang ditandai pada foto, yaitu", [k for k in matches if k in visual and answers.get(k) == "yes"]),
        ("Pengamat mencatat", [k for k in matches if k not in visual]),
    ):
        if keys:
            names = [SIGNS[k].lower() for k in keys]
            joined = ", ".join(names[:-1]) + " dan " + names[-1] if len(names) > 1 else names[0]
            sentences.append(f"{source} {joined}.")
    return " ".join(sentences)


def explain(candidates, positive, answers, visual):
    context = ", ".join(SIGNS[key] for key in SIGNS if key in positive)
    available = language.installed()
    used = False

    def select(task, options):
        nonlocal available, used
        if available and len(options) > 1:
            try:
                index = language.choose(task, context, options)
                used = True
                return options[index]
            except Exception:
                app.logger.exception("Kembali ke urutan pustaka")
                available = False
        return options[0]

    results = []
    related = set()
    for row in candidates:
        paper = PAPERS[row["code"]]
        related.update(key for keys, _ in paper["passages"] for key in keys)
        passage = select("Pilih ringkasan paling relevan dengan tanda yang diamati.", row["options"])
        intro = describe(row["matches"], visual, answers)
        text = f"{intro} {passage} {paper['limit']}"
        results.append(dict(code=row["code"], text=text, matches=row["matches"]))
    pending = [SIGNS[key] for key in SIGNS if key in related - positive and answers.get(key, "?") == "?"]
    question = select("Pilih satu tanda tambahan yang perlu ditanyakan kepada pengamat.", pending) if pending else None
    return results, question, used


@app.post("/api/skrining")
def screen():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify(error="Kirim data pengamatan dalam format JSON."), 400
    answers = data.get("answers", {})
    if not isinstance(answers, dict) or any(
        key not in SIGNS or value not in ("yes", "no", "?") for key, value in answers.items()
    ):
        return jsonify(error="Pilihan pengamatan tidak valid."), 400
    token = data.get("token")
    visual = set()
    if token is not None:
        try:
            if not isinstance(token, str) or len(token) > 1024:
                raise BadData("Token tidak valid")
            visual = set(signer.loads(token, max_age=7200))
        except BadData:
            return jsonify(error="Hasil foto sudah tidak berlaku. Pilih ulang fotonya."), 400
    if token is None and not any(value != "?" for value in answers.values()):
        return jsonify(error="Tambahkan foto atau jawab setidaknya satu pengamatan dengan Ya atau Tidak."), 400
    denied = {key for key, value in answers.items() if value == "no"}
    conflicts = visual & denied
    positive = (visual - conflicts) | {key for key, value in answers.items() if value == "yes"}
    results, question, used = explain(lookup(positive), positive, answers, visual)
    if (visual | positive) & {"neck", "paralysis", "breath"}:
        status, urgency = "Segera hubungi dokter hewan", "urgent"
    elif positive or conflicts:
        status, urgency = "Konsultasikan dengan dokter hewan", "review"
    else:
        status, urgency = "Belum dapat disimpulkan", "unknown"
    return jsonify(
        case_id="DA-" + secrets.token_hex(4).upper(),
        time=datetime.now().astimezone().isoformat(timespec="seconds"),
        status=status, urgency=urgency, conflicts=sorted(conflicts),
        positive=sorted(positive), results=results, question=question,
        llm=language.MODEL_NAME if used else None,
    )


if __name__ == "__main__":
    import sys
    import webbrowser
    from waitress import create_server

    port = int(os.getenv("DATHAFA_PORT", "8000"))
    url = f"http://127.0.0.1:{port}"
    server = create_server(app, host=os.getenv("DATHAFA_HOST", "127.0.0.1"), port=port)
    print(f"DathafaApps siap di {url}", flush=True)
    if "--buka" in sys.argv:
        webbrowser.open(url)
    server.run()
