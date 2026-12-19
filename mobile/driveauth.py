from hashlib import sha256
import json
import re
import secrets
import time

from flask import g, jsonify, request
from werkzeug.security import check_password_hash

import accounts
from accounts import AccountError
import activitylog
import driveclient
from flock import database
import proofs
from whatsappalerts import save_config

CALLBACK = "/drive/callback"
HOST = "dathafaapps.pythonanywhere.com"
INVALID = "Permintaan Google sudah kedaluwarsa atau berbeda sesi. Hubungkan ulang dari dashboard admin."


def _read(path):
    try:
        return json.loads(path.read_text("utf8"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError):
        raise AccountError("Pengaturan Google Drive tidak terbaca. Periksa penyimpanan server.", 503)


def _uri():
    if accounts._local():
        return "http://" + request.host + CALLBACK
    return "https://" + HOST + CALLBACK


def _masked(config):
    with database() as db:
        return jsonify(configured=bool(config), redirect_uri=_uri(),
                       linked=proofs.drive_linked(db), **proofs.drive_usage(db))


def _digest(value):
    return sha256(value.encode("utf8")).hexdigest()


def _audit(db, text):
    activitylog.record(db, "activity", text, actor=g.user["username"])


def _verify(folder, password):
    accounts._limit(folder, "drive-settings")
    password = accounts._password(password)
    with accounts._db(folder) as db:
        row = db.execute("SELECT password_hash FROM accounts WHERE id=?", (g.user["id"],)).fetchone()
    if not row or not check_password_hash(row[0], password):
        raise AccountError("Kata sandi admin salah.", 403)


def install_drive(app, folder):
    settings = folder / "drive.json"
    pending = folder / "drive.pending.json"
    app.config["DRIVE_CONFIG"] = lambda: _read(settings)

    @app.get(CALLBACK)
    def drive_callback():
        return """<!doctype html><html lang="id"><head><meta charset="utf-8">
        <meta name="viewport" content="width=device-width,initial-scale=1">
        <meta name="color-scheme" content="dark light">
        <title>Google Drive · DathafaApps</title>
        <script defer src="/static/v3/drive.js"></script></head><body>
        <main><h1>DathafaApps</h1><p id="drive-result" role="status">Memeriksa izin Google Drive…</p>
        <a id="drive-return" href="/app-v3">Kembali ke aplikasi</a></main></body></html>""", 200, {
            "Content-Security-Policy": "default-src 'none'; script-src 'self'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'"
        }

    @app.errorhandler(driveclient.DriveError)
    def drive_error(error):
        return jsonify(error=str(error)), 503

    @app.route("/api/admin/drive", methods=["GET", "POST"])
    def drive_settings():
        if not g.user.get("is_primary"):
            raise AccountError("Hanya admin utama yang dapat mengatur Google Drive.", 403)
        if request.method == "GET":
            return _masked(_read(settings))
        body = request.get_json(silent=True)
        op = body.get("action") if isinstance(body, dict) else None
        if op not in ("connect", "complete", "pause", "resume", "remove"):
            raise AccountError("Tindakan tidak dikenal.")
        if op in ("connect", "complete"):
            if request.headers.get("Origin") == accounts.ANDROID or (
                    not accounts._local() and request.host != HOST):
                raise AccountError("Buka situs DathafaApps di Safari atau Chrome untuk menghubungkan Google Drive.", 400)
        if op in ("connect", "remove"):
            _verify(folder, body.get("password"))
        with accounts._db(folder, True) as db:
            accounts._require_primary(db)
            config = _read(settings)
            if op == "connect":
                client, secret = body.get("client_id"), body.get("client_secret")
                if not isinstance(client, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{3,200}\.apps\.googleusercontent\.com", client):
                    raise AccountError("Masukkan Client ID aplikasi web dari Google Cloud.")
                if not isinstance(secret, str) or not re.fullmatch(r"[a-zA-Z0-9._~-]{12,256}", secret):
                    raise AccountError("Periksa Client Secret dari Google Cloud.")
                state = secrets.token_urlsafe(32)
                save_config(pending, dict(state=_digest(state), session=_digest(g.session_digest),
                    expires=time.time()+600, client_id=client, client_secret=secret, uri=_uri()))
                return jsonify(url=driveclient.auth_url(client, _uri(), state))
            if op == "complete":
                state, code = body.get("state"), body.get("code")
                item = _read(pending)
                if item and item["expires"] <= time.time():
                    pending.unlink(missing_ok=True)
                    item = None
                if (not item or not isinstance(state, str) or item["uri"] != _uri()
                        or not secrets.compare_digest(item["state"], _digest(state))
                        or not secrets.compare_digest(item["session"], _digest(g.session_digest))):
                    raise AccountError(INVALID, 403)
                pending.unlink()
                if not isinstance(code, str) or not 1 <= len(code) <= 4096:
                    raise AccountError("Izin Google dibatalkan. Pengaturan lama tetap berlaku.")
            elif not config:
                raise AccountError("Google Drive belum terhubung.")
            elif op == "remove":
                with database(write=True) as farm:
                    if proofs.drive_linked(farm):
                        raise AccountError("Masih ada foto tertaut atau menunggu penghapusan. Gunakan Jeda unggahan.", 409)
                    settings.unlink()
                    pending.unlink(missing_ok=True)
                _audit(db, "Putuskan koneksi Google Drive")
                return _masked(None)
            else:
                config["active"] = op == "resume"
                config["revision"] = secrets.token_hex(12)
                save_config(settings, config)
                _audit(db, "Aktifkan unggahan Google Drive" if config["active"] else "Jeda unggahan Google Drive")
                return _masked(config)
        client, secret = item["client_id"], item["client_secret"]
        token = driveclient.exchange(client, secret, item["uri"], code)
        fresh = dict(client_id=client, client_secret=secret, refresh_token=token, active=True,
                     folder_id=(config or {}).get("folder_id"), revision=secrets.token_hex(12))
        fresh["folder_id"] = driveclient.folder(fresh)
        with accounts._db(folder, True) as db:
            accounts._require_primary(db)
            if config != _read(settings) or pending.exists():
                raise AccountError("Pengaturan berubah. Buka kembali dashboard admin.", 409)
            save_config(settings, fresh)
            _audit(db, "Hubungkan Google Drive")
        return _masked(fresh)
