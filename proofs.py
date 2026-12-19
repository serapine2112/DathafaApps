from base64 import b64decode, b64encode
import binascii
from hashlib import sha256
import re
import sqlite3

from flask import current_app, g, jsonify, request


MAX_BYTES = 32 * 1024
MAX_EDGE = 480
MAX_ID = (1 << 63) - 1
NEXT_MARKER = re.compile(rb"\xff(?![\x00\xd0-\xd7\xff])")


def _jpeg(raw):
    if raw[:2] != b"\xff\xd8" or raw[-2:] != b"\xff\xd9":
        return False
    pos = 2
    components = set()
    quantized = huffman = scanned = False
    while pos < len(raw):
        if raw[pos] != 255:
            return False
        while pos < len(raw) and raw[pos] == 255:
            pos += 1
        if pos >= len(raw):
            return False
        marker = raw[pos]
        pos += 1
        if marker == 0xd9:
            return scanned and pos == len(raw)
        size = int.from_bytes(raw[pos:pos+2], "big")
        if size < 3 or pos + size > len(raw) - 2:
            return False
        data = raw[pos+2:pos+size]
        pos += size
        if marker in (0xc0, 0xc1, 0xc2):
            if components or len(data) < 9 or data[0] != 8 or data[5] not in (1, 3):
                return False
            height = int.from_bytes(data[1:3], "big")
            width = int.from_bytes(data[3:5], "big")
            if not (1 <= width <= MAX_EDGE and 1 <= height <= MAX_EDGE):
                return False
            components = set(data[6::3])
            if len(data) != 6 + 3 * data[5] or len(components) != data[5]:
                return False
        elif marker in (0xdb, 0xc4):
            i = 0
            while i < len(data):
                if data[i] & 0xef > 3:
                    return False
                if marker == 0xdb:
                    i += 1 + (128 if data[i] & 16 else 64)
                    quantized = True
                else:
                    symbols = sum(data[i+1:i+17])
                    if not 1 <= symbols <= 256:
                        return False
                    i += 17 + symbols
                    huffman = True
            if i != len(data):
                return False
        elif marker == 0xda:
            count = data[0]
            if not (quantized and huffman and 1 <= count <= len(components)):
                return False
            if len(data) != 4 + 2 * count or not set(data[1:-3:2]) <= components:
                return False
            end = NEXT_MARKER.search(raw, pos)
            if not end or end.start() == pos:
                return False
            pos = end.start()
            scanned = True
        elif marker == 0xdd:
            if len(data) != 2:
                return False
        elif not (0xe0 <= marker <= 0xef or marker == 0xfe):
            return False
    return False


def _exists(db, table="record_proofs"):
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone()


def _config():
    provider = current_app.config.get("DRIVE_CONFIG")
    return provider() if provider else None


def drive_active():
    config = _config()
    return bool(config and config.get("active"))


def drive_linked(db):
    if not _exists(db, "record_drive_proofs"):
        return False
    return bool(db.execute("""SELECT EXISTS(
        SELECT 1 FROM record_drive_proofs
        WHERE file_id IS NOT NULL OR reserved > CAST(strftime('%s','now') AS INTEGER) - 300
    ) OR EXISTS(SELECT 1 FROM drive_cleanup)""").fetchone()[0])


def drive_usage(db):
    count = used = pending = 0
    if _exists(db, "record_drive_proofs"):
        count, used = db.execute("""SELECT COUNT(*), COALESCE(SUM(size),0)
            FROM record_drive_proofs WHERE file_id IS NOT NULL""").fetchone()
        pending = db.execute("SELECT COUNT(*) FROM drive_cleanup").fetchone()[0]
    return dict(drive_active=drive_active(), drive_used=used, drive_count=count, drive_pending=pending)


def _local_usage(db):
    used = 0
    if _exists(db):
        used = db.execute("SELECT COALESCE(SUM(size),0) FROM record_proofs").fetchone()[0]
    return {"used": used, "limit": int(current_app.config.get("PROOF_QUOTA_BYTES", 20 * 1024 * 1024))}


def proof_usage(db):
    result = _local_usage(db)
    if current_app.config.get("DRIVE_CONFIG"):
        result.update(drive_usage(db))
    return result


def _reserve_upload(db, record_id, raw, config):
    db.execute("""CREATE TABLE IF NOT EXISTS record_drive_proofs (
        record_id INTEGER PRIMARY KEY REFERENCES records(id) ON DELETE CASCADE,
        folder_id TEXT NOT NULL,
        file_id TEXT UNIQUE,
        size INTEGER NOT NULL CHECK (size BETWEEN 1 AND 32768),
        digest TEXT NOT NULL,
        reserved INTEGER NOT NULL DEFAULT (strftime('%s','now'))
    )""")
    db.execute("""CREATE TABLE IF NOT EXISTS drive_cleanup (
        file_id TEXT PRIMARY KEY, folder_id TEXT NOT NULL, record_id INTEGER NOT NULL,
        attempts INTEGER NOT NULL DEFAULT 0
    )""")
    db.execute("""CREATE TRIGGER IF NOT EXISTS queue_drive_removal
        AFTER DELETE ON record_drive_proofs WHEN OLD.file_id IS NOT NULL BEGIN
            INSERT OR IGNORE INTO drive_cleanup(file_id, folder_id, record_id)
            VALUES(OLD.file_id, OLD.folder_id, OLD.record_id);
        END""")
    db.execute("""INSERT INTO record_drive_proofs(record_id, folder_id, size, digest)
                  VALUES(?, ?, ?, ?)""", (record_id, config["folder_id"], len(raw), sha256(raw).hexdigest()))
    g.drive_upload = (record_id, raw, config)


def save_proof(db, record_id, encoded):
    invalid = "Foto harus berupa JPEG hingga 480 × 480 piksel dan 32 KiB."
    if not isinstance(encoded, str) or not encoded or len(encoded) > 4 * ((MAX_BYTES + 2) // 3):
        raise ValueError(invalid)
    try:
        raw = b64decode(encoded, validate=True)
    except (binascii.Error, ValueError):
        raise ValueError(invalid) from None
    if len(raw) > MAX_BYTES or b64encode(raw).decode("ascii") != encoded or not _jpeg(raw):
        raise ValueError(invalid)
    if not db.execute("SELECT 1 FROM records WHERE id=?", (record_id,)).fetchone():
        raise ValueError("Catatan tidak ditemukan.")
    config = _config()
    if config and config.get("active"):
        _reserve_upload(db, record_id, raw, config)
        return False
    db.execute("""CREATE TABLE IF NOT EXISTS record_proofs (
        record_id INTEGER PRIMARY KEY REFERENCES records(id) ON DELETE CASCADE,
        size INTEGER NOT NULL CHECK (size=length(photo) AND size BETWEEN 1 AND 32768),
        photo BLOB NOT NULL
    )""")
    db.execute("CREATE INDEX IF NOT EXISTS proof_sizes ON record_proofs(size)")
    usage = _local_usage(db)
    previous = db.execute("SELECT size FROM record_proofs WHERE record_id=?", (record_id,)).fetchone()
    if usage["used"] - (previous[0] if previous else 0) + len(raw) > usage["limit"]:
        return False
    db.execute("""INSERT INTO record_proofs(record_id,size,photo) VALUES(?,?,?)
                  ON CONFLICT(record_id) DO UPDATE SET size=excluded.size,photo=excluded.photo""",
               (record_id, len(raw), raw))
    return True


def visible_proofs(db, user, ids):
    if not user or not user.get("id"):
        return []
    sources = []
    if _exists(db):
        sources.append("SELECT record_id FROM record_proofs")
    if _exists(db, "record_drive_proofs"):
        sources.append("SELECT record_id FROM record_drive_proofs WHERE file_id IS NOT NULL")
    if not sources:
        return []
    wanted = list(dict.fromkeys(i for i in ids if type(i) is int and 0 < i <= MAX_ID))
    admin = user.get("role") == "admin"
    visible = set()
    for i in range(0, len(wanted), 500):
        batch = wanted[i:i+500]
        placeholders = ",".join("?" for _ in batch)
        rows = db.execute(f"""SELECT p.record_id FROM ({" UNION ALL ".join(sources)}) p
                              JOIN records r ON r.id=p.record_id
                              WHERE p.record_id IN ({placeholders}) AND (? OR r.reporter_id=?)""",
                          (*batch, admin, user["id"]))
        visible.update(row[0] for row in rows)
    return [key for key in wanted if key in visible]


def _drive_for(folder_id):
    from driveclient import DriveError
    config = _config()
    if not config or config.get("folder_id") != folder_id:
        raise DriveError("Hubungkan kembali folder Google Drive semula.")
    return config


def _download(row):
    import driveclient
    folder_id, file_id, size, digest = row
    raw = driveclient.download(_drive_for(folder_id), file_id)
    if len(raw) != size or sha256(raw).hexdigest() != digest:
        raise driveclient.DriveError("Isi foto di Google Drive berubah. Periksa berkas aslinya.")
    return raw


def _remove_pending(database, record_id=None):
    with database() as db:
        if not _exists(db, "drive_cleanup"):
            return None
        row = db.execute("""SELECT file_id, folder_id FROM drive_cleanup
            WHERE ? IS NULL OR record_id=? ORDER BY attempts, rowid LIMIT 1""",
            (record_id, record_id)).fetchone()
    if not row:
        return None
    import driveclient
    file_id, folder_id = row
    try:
        driveclient.remove(_drive_for(folder_id), file_id)
    except driveclient.DriveError as exc:
        with database(write=True) as db:
            db.execute("UPDATE drive_cleanup SET attempts=attempts+1 WHERE file_id=?", (file_id,))
        return str(exc)
    with database(write=True) as db:
        db.execute("DELETE FROM drive_cleanup WHERE file_id=?", (file_id,))
    return None


def _finish_upload(database, record_id, raw, config):
    import driveclient
    try:
        file_id = driveclient.upload(config, raw)
    except driveclient.DriveError as exc:
        with database(write=True) as db:
            db.execute("DELETE FROM record_drive_proofs WHERE record_id=? AND file_id IS NULL", (record_id,))
        return dict(photo_saved=False, photo_error=str(exc))
    try:
        with database(write=True) as db:
            saved = db.execute("""UPDATE record_drive_proofs SET file_id=?
                WHERE record_id=? AND file_id IS NULL AND folder_id=? AND digest=?""",
                (file_id, record_id, config["folder_id"], sha256(raw).hexdigest())).rowcount
            if not saved:
                db.execute("INSERT OR IGNORE INTO drive_cleanup(file_id, folder_id, record_id) VALUES(?,?,?)",
                           (file_id, config["folder_id"], record_id))
    except (OSError, sqlite3.Error):
        try:
            driveclient.remove(config, file_id)
        except driveclient.DriveError:
            current_app.logger.error("Foto tanpa tautan perlu diperiksa di Google Drive.")
        raise
    if not saved:
        pending = _remove_pending(database, record_id)
        return dict(photo_saved=False, photo_pending=bool(pending), photo_error="Catatan sudah dihapus.")
    return dict(photo_saved=True)


def install_proofs(app):
    from flock import database

    @app.after_request
    def finish_drive(response):
        upload = g.pop("drive_upload", None)
        deleted = (request.endpoint, request.method) in {
            ("flock.delete_record", "DELETE"), ("remove_report_photo", "POST")}
        if not upload and not (deleted and app.config.get("DRIVE_CONFIG")):
            return response
        if not 200 <= response.status_code < 300 or not response.is_json:
            return response
        result = response.get_json()
        if upload:
            result["photo_storage"] = "drive"
            try:
                result.update(_finish_upload(database, *upload))
            except (ImportError, OSError, sqlite3.Error):
                result.update(photo_saved=False, photo_error="Foto gagal ditautkan ke Google Drive.")
        else:
            try:
                error = _remove_pending(database, request.view_args["record_id"])
                if error:
                    result.update(photo_pending=True, photo_error=error)
                if "usage" in result:
                    with database() as db:
                        result["usage"] = proof_usage(db)
            except (ImportError, OSError, sqlite3.Error):
                result.update(photo_pending=True, photo_error="Pembersihan Google Drive tertunda.")
        response.set_data(current_app.json.dumps(result))
        return response

    @app.get("/api/reports/<int:record_id>/photo")
    def report_photo(record_id):
        user = g.get("user")
        if not user or not user.get("id"):
            return jsonify(error="Masuk terlebih dahulu."), 401
        with database() as db:
            if record_id > MAX_ID:
                return jsonify(error="Foto tidak ditemukan."), 404
            owner = db.execute("SELECT reporter_id FROM records WHERE id=?", (record_id,)).fetchone()
            if not owner:
                return jsonify(error="Foto tidak ditemukan."), 404
            if user.get("role") != "admin" and owner[0] != user["id"]:
                return jsonify(error="Foto hanya dapat dilihat oleh pelapor atau admin."), 403
            local = _exists(db) and db.execute("SELECT photo FROM record_proofs WHERE record_id=?",
                                              (record_id,)).fetchone()
            remote = not local and _exists(db, "record_drive_proofs") and db.execute(
                """SELECT folder_id, file_id, size, digest FROM record_drive_proofs
                   WHERE record_id=? AND file_id IS NOT NULL""", (record_id,)).fetchone()
        if local:
            raw = local[0]
        elif remote:
            import driveclient
            try:
                raw = _download(remote)
            except driveclient.DriveError as exc:
                return jsonify(error=str(exc)), 503
        else:
            return jsonify(error="Foto tidak ditemukan."), 404
        response = jsonify(photo=b64encode(raw).decode("ascii"))
        response.headers["Cache-Control"] = "private, no-store"
        return response

    @app.post("/api/admin/reports/<int:record_id>/remove-photo")
    def remove_report_photo(record_id):
        user = g.get("user")
        if not user or not user.get("id"):
            return jsonify(error="Masuk terlebih dahulu."), 401
        if user.get("role") != "admin":
            return jsonify(error="Hanya admin yang dapat menghapus foto."), 403
        if request.get_json(silent=True) != {}:
            return jsonify(error="Permintaan penghapusan foto tidak valid."), 400
        with database(write=True) as db:
            if record_id > MAX_ID:
                return jsonify(error="Foto tidak ditemukan."), 404
            local = _exists(db) and db.execute(
                "DELETE FROM record_proofs WHERE record_id=?", (record_id,)).rowcount
            remote = _exists(db, "record_drive_proofs") and db.execute(
                "DELETE FROM record_drive_proofs WHERE record_id=? AND file_id IS NOT NULL", (record_id,)).rowcount
            if not local and not remote:
                return jsonify(error="Foto tidak ditemukan."), 404
            return jsonify(ok=True, usage=proof_usage(db))

    @app.post("/api/admin/drive/cleanup")
    def cleanup_drive():
        user = g.get("user")
        if not user or not user.get("id"):
            return jsonify(error="Masuk terlebih dahulu."), 401
        if user.get("role") != "admin" or not user.get("is_primary"):
            return jsonify(error="Hanya admin utama yang dapat membersihkan Google Drive."), 403
        if request.get_json(silent=True) != {}:
            return jsonify(error="Permintaan pembersihan tidak valid."), 400
        error = _remove_pending(database)
        with database() as db:
            usage = drive_usage(db)
        if error:
            return jsonify(error=error, usage=usage), 503
        return jsonify(ok=True, usage=usage)
