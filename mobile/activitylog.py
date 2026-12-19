from contextlib import closing
from datetime import date, datetime, timedelta, timezone
import re
import sqlite3
import time

from flask import g, has_request_context, jsonify, request

import devices

WIB = timezone(timedelta(hours=7))
DAYS = 90
MAX_ROWS = 20000
PAGE = 25
LOGIN_ISSUES = {
    "identity": "Pasangan nomor HP dan nama pengguna tidak cocok.",
    "secret": "Nomor HP dan nama pengguna cocok. Kata sandi tidak cocok.",
}


def initialize(db):
    db.execute("""CREATE TABLE IF NOT EXISTS activity_log(
        id INTEGER PRIMARY KEY AUTOINCREMENT, stamp INTEGER NOT NULL,
        category TEXT NOT NULL, action TEXT NOT NULL, success INTEGER NOT NULL,
        actor TEXT, target TEXT, detail TEXT NOT NULL,
        role TEXT, device TEXT, device_id TEXT, login_issue TEXT
    )""")
    columns = {col[1] for col in db.execute("PRAGMA table_info(activity_log)")}
    for field in ("role","device","device_id","login_issue"):
        if field not in columns:

            db.execute(f"ALTER TABLE activity_log ADD COLUMN {field} TEXT")
    db.execute("CREATE INDEX IF NOT EXISTS log_category ON activity_log(category,id)")
    db.execute("CREATE INDEX IF NOT EXISTS log_stamp ON activity_log(stamp)")
    db.execute("CREATE INDEX IF NOT EXISTS log_device ON activity_log(device_id,id)")
    prune(db, int(time.time()))


def prune(db, now):
    db.execute("DELETE FROM activity_log WHERE stamp<?", (now - DAYS*86400,))
    db.execute("DELETE FROM activity_log WHERE id <= (SELECT max(id) FROM activity_log)-?", (MAX_ROWS,))


def record(db, category, action, *, actor=None, target=None, detail="", success=True, role=None, login_issue=None):

    now = int(time.time())
    device = device_id = None
    if has_request_context():
        role = role or g.get("user", {}).get("role")

        info = g.get("session_device")
        if info:
            device, device_id = info["device"], info["id"]
        else:
            device = devices.anonymous()
    cur = db.execute("""INSERT INTO activity_log(
            stamp,category,action,success,actor,target,detail,role,device,device_id,login_issue)
        VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
        (now, category, action, int(success), actor, target, detail, role, device, device_id,
         login_issue if login_issue in LOGIN_ISSUES else None))
    prune(db, now)
    return cur.lastrowid


def platform():
    agent = request.user_agent.string.lower()
    if "iphone" in agent or "ipad" in agent:
        return "iPhone / iPad"
    if "android" in agent or request.headers.get("Origin") == "https://appassets.androidplatform.net":
        return "Android"
    if "windows" in agent:
        return "Windows"
    if "macintosh" in agent:
        return "Mac / iPad"
    return ""


def install_history(app, folder):
    path = folder / "access.sqlite3"

    @app.get("/api/admin/logs")
    def activity_page():
        if not g.get("user") or g.user["role"] != "admin" or g.user["must_change"]:
            return jsonify(error="Hanya admin yang dapat membuka log."), 403
        category = request.args.get("category", "all")
        username = request.args.get("username", "").strip().removeprefix("@")
        day = request.args.get("date", "")
        before = request.args.get("before", "")
        role = request.args.get("role", "")
        device = request.args.get("device", "")
        if (category not in ("login", "activity", "username", "all") or
                role not in ("", "all", "user", "admin") or
                (device and not devices.PUBLIC_ID.fullmatch(device)) or
                not re.fullmatch(r"[A-Za-z0-9._]{0,30}", username) or
                (before and not re.fullmatch(r"[1-9][0-9]{0,17}", before))):
            return jsonify(error="Periksa filter dan halaman log."), 400
        where = ["stamp>=?"]
        args = [int(time.time()) - DAYS * 86400]
        if category != "all":
            where.append("category=?")
            args.append(category)
        if role in ("user", "admin"):
            where.append("role=?")
            args.append(role)
        if device:
            where.append("device_id=?")
            args.append(device)
        if username:
            where.append("(instr(lower(actor),?)>0 OR instr(lower(target),?)>0)")
            args.extend([username.lower()]*2)
        if day:
            try:
                when = date.fromisoformat(day)
                if when.isoformat() != day or when.year < 2000 or when.year > 9998:
                    raise ValueError
                start = int(datetime.combine(when, datetime.min.time(), tzinfo=WIB).timestamp())
            except (ValueError, OverflowError, OSError):
                return jsonify(error="Pilih tanggal yang valid."), 400
            where.append("stamp>=? AND stamp<?")
            args.extend([start, start + 86400])
        if before:
            where.append("id<?")
            args.append(int(before))
        diagnostic = ",login_issue" if g.user["is_primary"] else ""
        with closing(sqlite3.connect(path, timeout=5)) as db:
            db.row_factory = sqlite3.Row
            rows = db.execute(f"SELECT id,stamp,category,action,success,actor,target,detail,role,device,device_id{diagnostic} "
                              "FROM activity_log WHERE " + " AND ".join(where) +
                              " ORDER BY id DESC LIMIT ?", [*args, PAGE+1]).fetchall()
        items = [dict(row) for row in rows[:PAGE]]
        if diagnostic:
            for item in items:
                hint = LOGIN_ISSUES.get(item.pop("login_issue"))
                if hint:
                    item["detail"] = hint
        return jsonify(items=items,
                       next_before=rows[PAGE-1]["id"] if len(rows)>PAGE else None,
                       days=DAYS, capacity=MAX_ROWS)

    @app.post("/api/activity/export")
    def client_export():

        return jsonify(ok=True)

    events = {
        "flock.submit_report": "Kirim laporan",
        "flock.record": "Tambah catatan",
        "flock.delete_record": "Hapus catatan",
        "flock.register_population": "Daftarkan kelompok",
        "flock.download_xls": "Unduh Excel dari server",
        "client_export": "Minta ekspor Excel di perangkat",
        "report_photo": "Buka bukti foto",
        "remove_report_photo": "Hapus bukti foto",
        "journal_edit": "Ubah rujukan jurnal",
    }

    @app.after_request
    def log_result(response):
        if request.method in ("OPTIONS", "HEAD"):
            return response
        event = request.endpoint
        ok = 200 <= response.status_code < 300
        manual = event == "login_account"
        qr = event == "login_qr" and request.path == "/api/auth/qr"

        failed = (manual or qr) and not ok and g.get("attempt_checked")
        user = g.get("user")
        if not failed and (not user or event not in events):
            return response
        try:
            with closing(sqlite3.connect(path, timeout=2)) as db, db:
                if failed:
                    target = role = None
                    if manual and g.get("attempt_name"):
                        found = db.execute("SELECT username,role FROM accounts WHERE username=?",
                                           (g.attempt_name,)).fetchone()
                        if found:
                            target, role = found
                    record(db, "login", "Masuk manual" if manual else "Masuk dengan QR",
                           target=target, role=role, success=False, detail=platform(),
                           login_issue=g.get("login_issue") if manual else None)
                else:
                    action, detail = events[event], ""
                    if event == "flock.record" and request.method == "PUT":
                        action = "Edit catatan"
                    if event == "journal_edit" and ok:
                        if request.get_json().get("reset") is True:
                            action = "Pulihkan rujukan jurnal"
                        detail = request.view_args["code"]
                    elif event in ("flock.record", "flock.delete_record", "flock.submit_report",
                                   "report_photo", "remove_report_photo") and ok:
                        rid = request.view_args.get("record_id")
                        if not rid:
                            rid = response.get_json()["id"]
                        detail = "Catatan #" + str(rid)
                    elif event == "flock.register_population" and ok:
                        detail = str(response.get_json()["count"]) + " ekor"
                    record(db, "activity", action, actor=user["username"], detail=detail, success=ok)
        except sqlite3.Error:

            app.logger.warning("Log aktivitas gagal ditulis. Periksa penyimpanan server.")
        return response
