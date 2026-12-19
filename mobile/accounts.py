from contextlib import closing, contextmanager
from datetime import datetime, timezone
from getpass import getpass
import hashlib
from pathlib import Path
import re
import secrets
import sqlite3
import time

from flask import g, jsonify, request
from werkzeug.security import check_password_hash, generate_password_hash
import activitylog
import devices


ANDROID = "https://appassets.androidplatform.net"
PBKDF = "pbkdf2:sha256:600000"
REMEMBER_TTL = 30 * 86400
SESSION_TTL = 12 * 3600
RESET_TTL = 15 * 60
QR_TTL = 5 * 60
INVALID_QR = "Kode QR tidak berlaku atau sudah dipakai. Minta kode baru kepada admin utama."
UNKNOWN_HASH = PBKDF + "$noaccount$" + "0" * 64
INVALID_LOGIN = ("Nomor HP, nama pengguna, atau kata sandi belum cocok. Cek nomor dan @nama pengguna "
                 "di menu Akun saya pada HP yang sudah masuk. Coba ketik ulang kata sandi tanpa isi otomatis.")
EXPIRED = "Sesi berakhir. Silakan masuk kembali."
INVISIBLE_MARKS = re.compile(r"[\u00ad\u061c\u200b-\u200f\u2060\u2066-\u2069\ufeff]")
PHONE_CHARS = str.maketrans("０１２３４５６７８９٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹＋（）－", "0123456789" * 3 + "+()-")


class AccountError(ValueError):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


@contextmanager
def _db(folder, write=False):
    with closing(sqlite3.connect(folder / "access.sqlite3", timeout=10)) as db, db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        if write:
            db.execute("BEGIN IMMEDIATE")
        yield db


def _initialize(folder):
    folder.mkdir(parents=True, exist_ok=True)

    with _db(folder) as db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS accounts (
                id INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                username TEXT COLLATE NOCASE,
                phone TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL CHECK(role IN ('admin','user')),
                status TEXT NOT NULL CHECK(status IN ('pending','active','disabled')),
                created_at TEXT NOT NULL,
                reset_until INTEGER
            );
            CREATE TABLE IF NOT EXISTS auth_sessions (
                digest TEXT PRIMARY KEY,
                account_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
                expires INTEGER NOT NULL
            );
            CREATE INDEX IF NOT EXISTS account_sessions ON auth_sessions(account_id);
            CREATE INDEX IF NOT EXISTS session_expiry ON auth_sessions(expires);
            CREATE TABLE IF NOT EXISTS login_qr (
                account_id INTEGER PRIMARY KEY REFERENCES accounts(id) ON DELETE CASCADE,
                issuer_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
                digest TEXT NOT NULL UNIQUE,
                expires INTEGER NOT NULL,
                CHECK (account_id <> issuer_id)
            );
            CREATE INDEX IF NOT EXISTS account_role ON accounts(role);
            CREATE TABLE IF NOT EXISTS auth_attempts (
                scope TEXT PRIMARY KEY,
                attempts INTEGER NOT NULL,
                expires INTEGER NOT NULL
            );
            CREATE INDEX IF NOT EXISTS attempt_expiry ON auth_attempts(expires);
        """)


        db.execute("BEGIN IMMEDIATE")
        if "username" not in {col["name"] for col in db.execute("PRAGMA table_info(accounts)")}:
            db.execute("ALTER TABLE accounts ADD COLUMN username TEXT COLLATE NOCASE")
        db.execute("CREATE UNIQUE INDEX IF NOT EXISTS account_username ON accounts(username COLLATE NOCASE)")
        db.execute("DELETE FROM auth_sessions WHERE account_id IN (SELECT id FROM accounts WHERE username IS NULL)")
        devices.initialize(db)
        activitylog.initialize(db)


def normalize_phone(value):
    raw = INVISIBLE_MARKS.sub("", value).translate(PHONE_CHARS) if isinstance(value, str) else ""
    compact = re.sub(r"[\s().\-\u2010-\u2015\u2212]", "", raw)
    match = re.fullmatch(r"(?:0|\+?620?)?(8[0-9]{8,11})", compact)
    if not match:
        raise AccountError("Gunakan nomor HP Indonesia, misalnya 081234567890.")
    return "+62" + match[1]


def _name(value):
    name = " ".join(value.split()) if isinstance(value, str) else ""
    if (not 2 <= len(name) <= 80 or not name[0].isalpha()
            or any(not (c.isalnum() or c in " .,'’-/") for c in name)):
        raise AccountError("Masukkan nama 2–80 karakter, diawali huruf.")
    return name


def _username(value):
    if isinstance(value, str):
        value = re.sub(r"^[@＠]", "", INVISIBLE_MARKS.sub("", value).strip()).strip()
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9._]{3,30}", value):
        raise AccountError("Gunakan 3–30 karakter untuk username. Pilih huruf A–Z, angka, titik, atau garis bawah.")
    return value


def _password(value):
    if (not isinstance(value, str) or not 8 <= len(value) <= 128 or not value.strip()
            or re.search(r"[\x00\r\n\ud800-\udfff]", value)):
        raise AccountError("Kata sandi harus terdiri dari 8–128 karakter.")
    return value


def _primary_id(db):

    return db.execute("SELECT MIN(id) FROM accounts WHERE role='admin'").fetchone()[0]


def _public(row, primary_id=None):
    fields = ("id", "name", "username", "phone", "role", "status", "created_at")
    return {**{k: row[k] for k in fields}, "must_change": row["reset_until"] is not None,
            "is_primary": row["role"] == "admin" and row["id"] == primary_id}


def _insert(db, name, username, phone, password_hash, admin=False):
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    try:
        db.execute("""INSERT INTO accounts(name,username,phone,password_hash,role,status,created_at)
                      VALUES(?,?,?,?,?,?,?)""", (name, username, phone, password_hash,
                        "admin" if admin else "user", "active" if admin else "pending", now))
    except sqlite3.IntegrityError:
        raise AccountError("Nomor HP atau username sudah terdaftar. Hubungi admin untuk bantuan.", 409) from None
    activitylog.record(db, "username", "Buat admin" if admin else "Daftar akun",
                        target=username, role="admin" if admin else "user",
                        detail="Konsol server" if admin else "Menunggu persetujuan")


def _digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def _limit(folder, purpose, phone=None):
    now = int(time.time())
    limits = [(_digest(purpose + ":" + (request.remote_addr or "local")), 60 if phone else 15)]
    if phone:
        limits.append((_digest("phone:" + phone), 8))
    with _db(folder, True) as db:
        db.execute("DELETE FROM auth_attempts WHERE expires<=?", (now,))
        for scope, limit in limits:
            row = db.execute("SELECT attempts FROM auth_attempts WHERE scope=?", (scope,)).fetchone()
            if row and row[0] >= limit:
                raise AccountError("Terlalu banyak percobaan. Coba lagi dalam 5 menit.", 429)
            db.execute("""INSERT INTO auth_attempts VALUES(?,1,?) ON CONFLICT(scope)
                          DO UPDATE SET attempts=attempts+1""", (scope, now + 300))


def _revoke(db, user):
    db.execute("DELETE FROM auth_sessions WHERE account_id=?", (user["id"],))
    db.execute("DELETE FROM login_qr WHERE account_id=? OR issuer_id=?", (user["id"], user["id"]))
    db.execute("DELETE FROM auth_attempts WHERE scope=?", (_digest("phone:" + user["phone"]),))


def _check_user(row, expected_hash, username, now):
    if (not row or row["password_hash"] != expected_hash
            or (row["username"] is not None and row["username"].lower() != username.lower())):
        raise AccountError(INVALID_LOGIN, 401)
    if row["status"] == "pending":
        raise AccountError("Akun menunggu persetujuan admin.", 403)
    if row["status"] != "active":
        raise AccountError("Akun dinonaktifkan. Hubungi admin.", 403)
    if row["reset_until"] is not None and row["reset_until"] <= now:
        raise AccountError("Kata sandi sementara kedaluwarsa. Minta yang baru kepada admin.", 401)


def _local():
    return (request.host.partition(":")[0] in ("localhost", "127.0.0.1") or
            request.host == "[::1]" or request.host.startswith("[::1]:")) and not request.is_secure


def _cookie():
    return "dathafa_local" if _local() else "__Host-dathafa"


def _session_token():
    auth = request.headers.get("Authorization")
    if auth is not None:
        match = re.fullmatch(r"Bearer ([A-Za-z0-9_-]{43})", auth)
        return match[1] if match else None
    if request.headers.get("Origin") == ANDROID:
        return None
    cookie = request.cookies.get(_cookie(), "")
    return cookie if re.fullmatch(r"[A-Za-z0-9_-]{43}", cookie) else None


def _clear_cookie(response):
    response.delete_cookie(_cookie(), path="/", secure=not _local(), httponly=True, samesite="Strict")
    return response


def _start_session(db, row, now, remember=False, claimed=False):
    token = secrets.token_urlsafe(32)
    previous = _session_token()
    if previous:
        db.execute("DELETE FROM auth_sessions WHERE digest=?", (_digest(previous),))
    expiry = row["reset_until"] or now + (REMEMBER_TTL if remember else SESSION_TTL)
    db.execute("DELETE FROM auth_sessions WHERE expires<=?", (now,))
    digest = _digest(token)
    db.execute("INSERT INTO auth_sessions VALUES(?,?,?)", (digest, row["id"], expiry))
    g.session_device = devices.register(db, digest, now, request.get_json().get("device"))
    user = _public(row, _primary_id(db))
    if claimed:
        activitylog.record(db, "username", "Tetapkan username akun lama",
                            target=row["username"], role=row["role"])
    activitylog.record(db, "login", "Masuk dengan QR" if request.endpoint == "login_qr" else "Masuk manual",
                        actor=row["username"], role=row["role"], detail=activitylog.platform())
    if request.headers.get("Origin") == ANDROID:
        return jsonify(user=user, token=token)
    response = jsonify(user=user)
    response.set_cookie(_cookie(), token, path="/", secure=not _local(), httponly=True,
                        samesite="Strict", max_age=REMEMBER_TTL if remember else None)
    return response


def _require_primary(db):

    if not g.user["is_primary"] or g.user["id"] != _primary_id(db):
        raise AccountError("Hanya admin utama yang dapat mengelola kode QR.", 403)
    active = db.execute("""SELECT 1 FROM auth_sessions s JOIN accounts a ON a.id=s.account_id
        WHERE s.digest=? AND s.expires>? AND a.id=? AND a.status='active'
        AND a.username IS NOT NULL AND a.reset_until IS NULL""",
        (g.session_digest, int(time.time()), g.user["id"])).fetchone()
    if not active:
        raise AccountError(EXPIRED, 401)


def _target(db, user_id):
    user = db.execute("SELECT * FROM accounts WHERE id=?", (user_id,)).fetchone()
    if not user:
        raise AccountError("Akun tidak ditemukan.", 404)
    if user["role"] == "admin":
        raise AccountError("Akun admin hanya dapat dikelola dari konsol server.", 403)
    return user


def install_auth(app, folder):
    folder = Path(folder)
    _initialize(folder)
    activitylog.install_history(app, folder)

    @app.errorhandler(AccountError)
    def auth_error(error):
        return jsonify(error=str(error)), error.status

    @app.before_request
    def identify():
        if not request.path.startswith("/api/"):
            return
        if request.method == "OPTIONS":
            return "", 204
        origin = request.headers.get("Origin")
        allowed = {ANDROID, "https://" + request.host}
        if _local():
            allowed.add("http://" + request.host)
        if ((origin is not None and origin not in allowed) or
                (origin is None and request.headers.get("Sec-Fetch-Site") == "cross-site")):
            raise AccountError("Asal permintaan tidak diizinkan.", 403)
        public = request.method == "POST" and request.path in (
            "/api/auth/login", "/api/auth/register", "/api/auth/qr", "/api/auth/qr/preview")
        if not public:
            token = _session_token()
            if not token:
                raise AccountError(EXPIRED, 401)
            g.session_digest = _digest(token)
            now = int(time.time())
            with _db(folder) as db:
                row = db.execute("""SELECT a.* FROM auth_sessions s JOIN accounts a ON a.id=s.account_id
                    WHERE s.digest=? AND s.expires>? AND a.status='active' AND a.username IS NOT NULL
                    AND (a.reset_until IS NULL OR a.reset_until>?)""", (g.session_digest, now, now)).fetchone()
                if not row:
                    raise AccountError(EXPIRED, 401)
                g.user = _public(row, _primary_id(db) if row["role"] == "admin" else None)
                if request.endpoint != "device_heartbeat":
                    g.session_device = devices.touch(db, g.session_digest, now)
                    if not g.session_device:
                        raise AccountError(EXPIRED, 401)
            g.name = row["name"]
            if g.user["must_change"] and request.path not in (
                    "/api/me", "/api/auth/password", "/api/auth/logout"):
                raise AccountError("Ganti kata sandi sementara terlebih dahulu.", 403)
            if request.path.startswith("/api/admin/") and g.user["role"] != "admin":
                raise AccountError("Hanya admin yang dapat mengelola pengguna.", 403)
        if request.method in ("POST", "PUT", "PATCH", "DELETE"):
            if request.mimetype != "application/json":
                raise AccountError("Gunakan format JSON.", 415)
            if not isinstance(request.get_json(silent=True), dict):
                raise AccountError("Isi data dalam format JSON.")

    @app.post("/api/auth/register")
    def register_account():
        body = request.get_json()
        name, phone = _name(body.get("name")), normalize_phone(body.get("phone"))
        username = _username(body.get("username"))
        password = _password(body.get("password"))
        _limit(folder, "register")
        password_hash = generate_password_hash(password, method=PBKDF)
        with _db(folder, True) as db:
            _insert(db, name, username, phone, password_hash)
        return jsonify(status="pending", message="Pendaftaran berhasil. Tunggu persetujuan admin."), 201

    @app.post("/api/auth/login")
    def login_account():
        body = request.get_json()
        try:
            phone = normalize_phone(body.get("phone"))
            username = _username(body.get("username"))
            password = _password(body.get("password"))
        except AccountError:
            raise AccountError(INVALID_LOGIN, 401) from None
        _limit(folder, "login", phone)
        g.attempt_checked = True
        g.attempt_name = username
        with _db(folder) as db:
            found = db.execute("SELECT username,password_hash FROM accounts WHERE phone=?", (phone,)).fetchone()
        password_hash = found["password_hash"] if found else UNKNOWN_HASH
        valid = check_password_hash(password_hash, password)
        if not found or (found["username"] is not None and found["username"].lower() != username.lower()):
            g.login_issue = "identity"
            raise AccountError(INVALID_LOGIN, 401)
        if not valid:
            if found["username"] is not None:
                g.login_issue = "secret"
            raise AccountError(INVALID_LOGIN, 401)

        with _db(folder, True) as db:


            now = int(time.time())
            row = db.execute("SELECT * FROM accounts WHERE phone=?", (phone,)).fetchone()
            _check_user(row, password_hash, username, now)
            if body.get("admin_only") is True and row["role"] != "admin":
                raise AccountError("Gunakan akun admin untuk masuk di sini.", 403)
            user_id = row["id"]
            claimed = row["username"] is None
            if claimed:
                try:
                    db.execute("UPDATE accounts SET username=? WHERE id=? AND username IS NULL", (username, user_id))
                except sqlite3.IntegrityError:
                    raise AccountError("Username sudah digunakan. Pilih username lain.", 409) from None
                row = db.execute("SELECT * FROM accounts WHERE id=?", (user_id,)).fetchone()
            until = row["reset_until"]
            remember = (body.get("remember") is True and until is None
                        and body.get("admin_only") is not True)
            if until is not None:
                _revoke(db, row)
            else:
                db.execute("DELETE FROM auth_attempts WHERE scope=?", (_digest("phone:" + phone),))
            return _start_session(db, row, now, remember, claimed)

    @app.post("/api/auth/qr", defaults={"preview": False})
    @app.post("/api/auth/qr/preview", defaults={"preview": True})
    def login_qr(preview):
        _limit(folder, "preview-qr" if preview else "login-qr")
        g.attempt_checked = not preview
        token = request.get_json().get("token")
        if not isinstance(token, str) or not re.fullmatch(r"[A-Za-z0-9_-]{43}", token):
            raise AccountError(INVALID_QR, 401)

        with _db(folder, write=not preview) as db:
            now = int(time.time())
            row = db.execute("""SELECT a.* FROM login_qr q
                JOIN accounts a ON a.id=q.account_id JOIN accounts i ON i.id=q.issuer_id
                WHERE q.digest=? AND q.expires>? AND i.id=? AND i.status='active'
                AND i.reset_until IS NULL AND i.username IS NOT NULL
                AND a.role='user' AND a.status='active'
                AND a.username IS NOT NULL AND a.reset_until IS NULL""",
                (_digest(token), now, _primary_id(db))).fetchone()
            if not row:
                raise AccountError(INVALID_QR, 401)
            if preview:
                return jsonify(username=row["username"])
            db.execute("DELETE FROM login_qr WHERE account_id=?", (row["id"],))
            return _start_session(db, row, now)

    @app.get("/api/me")
    def whoami():
        return jsonify(app="DathafaApps", user=g.user)

    @app.post("/api/me/device")
    def device_heartbeat():
        body = request.get_json()
        expected = body.get("user_id", g.user["id"])
        if type(expected) is not int or expected != g.user["id"]:
            raise AccountError("Akun di browser berubah. Muat ulang aplikasi.", 409)
        if "label" in body and body["label"] != "" and not devices.clean_text(body["label"]):
            raise AccountError("Pakai nama perangkat singkat hingga 48 karakter tanpa data pribadi.", 400)
        with _db(folder, write="label" in body) as db:
            previous = None
            if "label" in body:
                previous = db.execute("SELECT label FROM session_devices WHERE session_digest=?",
                                      (g.session_digest,)).fetchone()
            info = devices.touch(db, g.session_digest, int(time.time()), body)
            if not info:
                raise AccountError(EXPIRED, 401)
            if previous and previous["label"] != info["label"]:
                g.session_device = info
                activitylog.record(db, "activity", "Ubah nama perangkat" if info["label"] else "Hapus nama perangkat",
                                    actor=g.user["username"])
        return jsonify(ok=True, device=info)

    @app.get("/api/admin/devices")
    def list_devices():
        now = int(time.time())
        with _db(folder) as db:
            entries = devices.active(db, g.session_digest, now)
        return jsonify(now=now, online_seconds=devices.ONLINE_SECONDS, devices=entries)

    @app.post("/api/auth/logout")
    def logout_account():
        with _db(folder, True) as db:
            db.execute("DELETE FROM auth_sessions WHERE digest=?", (g.session_digest,))
            activitylog.record(db, "login", "Keluar", actor=g.user["username"], detail=activitylog.platform())
        return _clear_cookie(jsonify(ok=True))

    @app.post("/api/auth/password")
    def change_password():
        body = request.get_json()
        new = _password(body.get("new_password"))
        old = _password(body.get("current_password"))
        if old == new:
            raise AccountError("Pilih kata sandi baru yang berbeda.")
        _limit(folder, "password", g.user["phone"])
        with _db(folder) as db:
            row = db.execute("SELECT * FROM accounts WHERE id=?", (g.user["id"],)).fetchone()
        if not row or not check_password_hash(row["password_hash"], old):
            raise AccountError("Kata sandi saat ini salah.")
        password_hash = generate_password_hash(new, method=PBKDF)
        with _db(folder, True) as db:
            changed = db.execute("""UPDATE accounts SET password_hash=?, reset_until=NULL
                WHERE id=? AND password_hash=? AND status='active'
                AND EXISTS(SELECT 1 FROM auth_sessions WHERE digest=? AND expires>?)""",
                (password_hash, row["id"], row["password_hash"], g.session_digest, int(time.time()))).rowcount
            if not changed:
                raise AccountError(EXPIRED, 401)
            _revoke(db, row)
            activitylog.record(db, "username", "Ganti kata sandi", actor=g.user["username"])
        return _clear_cookie(jsonify(ok=True, message="Kata sandi diperbarui. Silakan masuk lagi."))

    @app.get("/api/admin/users")
    def account_list():
        with _db(folder) as db:
            primary = _primary_id(db)
            users = [_public(row, primary) for row in db.execute(
                "SELECT * FROM accounts ORDER BY status='pending' DESC, id DESC")]
            if g.user["is_primary"]:
                pending = {row[0] for row in db.execute(
                    "SELECT account_id FROM login_qr WHERE expires>?", (int(time.time()),))}
                for user in users:
                    user["qr_pending"] = user["id"] in pending
        return jsonify(users=users)

    @app.get("/api/admin/qr")
    def qr_access():
        with _db(folder) as db:
            _require_primary(db)
        return jsonify(ok=True)

    @app.post("/api/admin/users/<int:user_id>/qr")
    def issue_qr(user_id):
        with _db(folder, True) as db:
            _require_primary(db)
            row = _target(db, user_id)
            if row["status"] != "active" or not row["username"] or row["reset_until"] is not None:
                raise AccountError("Kode QR memerlukan akun petugas aktif dengan username dan kata sandi tetap.", 409)
            token = secrets.token_urlsafe(32)
            now = int(time.time())
            db.execute("DELETE FROM login_qr WHERE expires<=?", (now,))
            db.execute("""INSERT INTO login_qr(account_id,issuer_id,digest,expires) VALUES(?,?,?,?)
                ON CONFLICT(account_id) DO UPDATE SET issuer_id=excluded.issuer_id,
                digest=excluded.digest, expires=excluded.expires""",
                (user_id, g.user["id"], _digest(token), now + QR_TTL))
            activitylog.record(db, "activity", "Buat QR pegawai", actor=g.user["username"], target=row["username"])
        return jsonify(token=token, expires_in=QR_TTL)

    @app.post("/api/admin/users/<int:user_id>/qr/revoke")
    def revoke_qr(user_id):
        with _db(folder, True) as db:
            _require_primary(db)
            row = _target(db, user_id)
            if db.execute("DELETE FROM login_qr WHERE account_id=?", (user_id,)).rowcount:
                activitylog.record(db, "activity", "Cabut QR pegawai", actor=g.user["username"], target=row["username"])
        return jsonify(ok=True)

    @app.post("/api/admin/users/<int:user_id>/status")
    def account_status(user_id):
        status = request.get_json().get("status")
        if status not in ("active", "disabled"):
            raise AccountError("Status akun tidak valid.")
        with _db(folder, True) as db:
            row = _target(db, user_id)
            if row["status"] != status:
                db.execute("UPDATE accounts SET status=? WHERE id=?", (status, user_id))
                _revoke(db, row)
                action = "Nonaktifkan akun" if status == "disabled" else (
                    "Setujui akun" if row["status"] == "pending" else "Aktifkan akun")
                activitylog.record(db, "username", action, actor=g.user["username"],
                                    target=row["username"], detail="Akun #" + str(user_id))
        return jsonify(user={**_public(row), "status": status})

    @app.post("/api/admin/users/<int:user_id>/reset")
    def reset_password(user_id):
        temporary = secrets.token_urlsafe(16)
        password_hash = generate_password_hash(temporary, method=PBKDF)
        with _db(folder, True) as db:
            row = _target(db, user_id)
            if row["status"] != "active":
                raise AccountError("Aktifkan akun sebelum mengatur ulang kata sandi.", 409)
            db.execute("UPDATE accounts SET password_hash=?,reset_until=? WHERE id=?",
                       (password_hash, int(time.time()) + RESET_TTL, user_id))
            _revoke(db, row)
            activitylog.record(db, "username", "Reset kata sandi", actor=g.user["username"],
                                target=row["username"], detail="Akun #" + str(user_id))
        return jsonify(temporary_password=temporary, expires_in=RESET_TTL)


def manage_admin(folder, action, name=None, phone=None, username=None):
    if action not in ("admin", "reset-admin"):
        raise ValueError("Perintah admin tidak dikenal.")
    folder = Path(folder)
    _initialize(folder)
    if action == "admin":
        name = _name(name if name is not None else input("Nama admin: "))
        username = _username(username if username is not None else input("Username admin: "))
    phone = normalize_phone(phone if phone is not None else input("Nomor HP admin: "))
    with _db(folder) as db:
        row = db.execute("SELECT * FROM accounts WHERE phone=?", (phone,)).fetchone()
    if action == "admin" and row:
        raise AccountError("Nomor ini sudah terdaftar. Untuk admin lama gunakan reset-admin.", 409)
    if action == "reset-admin" and (not row or row["role"] != "admin"):
        raise AccountError("Nomor HP admin tidak ditemukan.", 404)
    password = _password(getpass("Kata sandi baru admin (8–128 karakter): "))
    if password != getpass("Ulangi kata sandi admin: "):
        raise AccountError("Kedua kata sandi tidak sama.")
    password_hash = generate_password_hash(password, method=PBKDF)
    with _db(folder, True) as db:
        if action == "admin":
            _insert(db, name, username, phone, password_hash, admin=True)
        else:
            db.execute("UPDATE accounts SET password_hash=?,reset_until=NULL WHERE id=? AND role='admin'",
                       (password_hash, row["id"]))
            _revoke(db, row)
            activitylog.record(db, "username", "Reset kata sandi admin", target=row["username"],
                                role="admin", detail="Konsol server")
    print("Akun admin siap digunakan." if action == "admin" else "Kata sandi admin sudah diubah.")
