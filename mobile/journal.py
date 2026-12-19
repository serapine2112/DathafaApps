from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
from urllib.parse import urlsplit

from flask import g, jsonify, request
from evidence import PAPERS


FIELDS = {"journal": 180, "title": 480, "citation": 180, "location": 250, "url": 800, "doi": 200}


def _digest(data):
    return sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def _text(value, maximum):
    if (not isinstance(value, str) or not value.strip() or len(value) > maximum
            or not value.isprintable() or any(c in value for c in "<>")):
        raise ValueError(f"Gunakan teks satu baris dengan panjang 1–{maximum} karakter.")
    return value.strip()


def _apply(paper, changes):
    if not isinstance(changes, dict) or not changes or changes.keys() - FIELDS.keys() - {"passages"}:
        raise ValueError("Hanya data rujukan dan isi ringkasan yang dapat diubah.")
    updated = dict(paper)
    for field, maximum in FIELDS.items():
        if field in changes:
            updated[field] = _text(changes[field], maximum)
    try:
        link = urlsplit(updated["url"])
        if (link.scheme != "https" or link.username is not None or link.port not in (443, None)
                or not re.fullmatch(r"(?:[a-z0-9-]+\.)+[a-z]{2,63}", link.hostname or "")
                or re.search(r"[\s\\]", updated["url"])):
            raise ValueError
    except ValueError:
        raise ValueError("Masukkan tautan HTTPS artikel yang valid.") from None
    if not re.fullmatch(r"10\.\d{4,9}/[a-zA-Z0-9_.:/();-]+", updated["doi"]):
        raise ValueError("Gunakan kode DOI lengkap tanpa awalan tautan.")
    if "passages" in changes:
        bodies = changes["passages"]
        if not isinstance(bodies, list) or len(bodies) != len(paper["passages"]):
            raise ValueError("Jumlah ringkasan harus sama dengan pustaka bawaan.")
        updated["passages"] = [(keys, _text(body, 750))
                               for (keys, _), body in zip(paper["passages"], bodies)]
    return updated


def _catalog(db):


    papers = dict(PAPERS)
    overrides = []
    for code, edition, data in db.execute("SELECT code,edition,data FROM journal_edits"):
        if code in PAPERS and edition == _digest(PAPERS[code]):
            papers[code] = _apply(PAPERS[code], json.loads(data))
            overrides.append(code)
    return dict(papers=papers, order=list(PAPERS), overrides=overrides,
                revisions={code:_digest(paper) for code,paper in papers.items()})


def install_journal(app, folder):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "journals.sqlite3"
    with closing(sqlite3.connect(path)) as db:
        db.execute("""CREATE TABLE IF NOT EXISTS journal_edits (
            code TEXT NOT NULL, edition TEXT NOT NULL, data TEXT NOT NULL,
            editor INTEGER NOT NULL, updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY(code,edition)
        )""")

    @app.get("/api/journals")
    def journal_catalog():
        if not g.get("user"):
            return jsonify(error="Masuk terlebih dahulu."), 401
        with closing(sqlite3.connect(path)) as db:
            return jsonify(_catalog(db))

    @app.put("/api/admin/journals/<code>")
    def journal_edit(code):
        if not g.get("user") or g.user["role"] != "admin":
            return jsonify(error="Hanya admin yang dapat mengubah pustaka."), 403
        if code not in PAPERS:
            return jsonify(error="Artikel tidak ditemukan."), 404
        body = request.get_json(silent=True)
        if not isinstance(body,dict) or set(body) not in ({"revision","changes"},{"revision","reset"}):
            return jsonify(error="Kirim revisi dan perubahan artikel."), 400
        with closing(sqlite3.connect(path,timeout=10)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            current = _catalog(db)
            if body["revision"] != current["revisions"][code]:
                return jsonify(error="Artikel telah berubah. Tutup formulir lalu buka ulang artikel."), 409
            base = PAPERS[code]
            edition = _digest(base)
            if body.get("reset") is True:
                db.execute("DELETE FROM journal_edits WHERE code=? AND edition=?", (code,edition))
            else:
                try:
                    updated = _apply(current["papers"][code], body.get("changes"))
                except ValueError as exc:
                    return jsonify(error=str(exc)), 400
                data = {key:updated[key] for key in FIELDS}
                data["passages"] = [text for _,text in updated["passages"]]
                db.execute("""INSERT OR REPLACE INTO journal_edits (code,edition,data,editor)
                              VALUES(?,?,?,?)""", (code,edition,json.dumps(data),g.user["id"]))
            return jsonify(_catalog(db))
