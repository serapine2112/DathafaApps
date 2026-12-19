from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, redirect_stdout
from io import StringIO
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
if (HERE / "desktop" / "flock.py").is_file():
    sys.path.insert(0, str(HERE / "desktop"))
    import flock
import accounts
from teamserver import create_app, ANDROID


ADMIN = dict(phone="081234560001", username="Admin.01", password="TestAdmin!2026")
USER = dict(phone="081234560002", username="Petugas_02", password="TestUser!2026")
NAME = "Petugas Dua"
LOGIN = "/api/auth/login"
REGISTER = "/api/auth/register"
USERS = "/api/admin/users"
QR_ACCESS = "/api/admin/qr"
QR_LOGIN = "/api/auth/qr"
MONTH = "/api/monthly"
ME = "/api/me"


class AccountTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(TemporaryDirectory()))
        with patch.object(accounts, "getpass", return_value=ADMIN["password"]), redirect_stdout(StringIO()):
            accounts.manage_admin(self.folder, "admin", "Pengelola", ADMIN["phone"], username=ADMIN["username"])
        self.app = self.new_app()
        self.admin, self.user = self.app.test_client(), self.app.test_client()
        response = self.admin.post(LOGIN, json=ADMIN)
        self.assertEqual(response.status_code, 200)
        self.admin_id = response.json["user"]["id"]

    def new_app(self):
        app = create_app(self.folder)
        app.config.update(TESTING=True, SERVER_NAME="dathafa.example", PREFERRED_URL_SCHEME="https")
        return app

    def register(self):

        response = self.user.post(REGISTER, json=dict(USER, name=NAME, role="admin", status="active"))
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json["status"], "pending")
        rows = self.admin.get(USERS).json["users"]
        self.assertTrue(all("password" not in r and "password_hash" not in r for r in rows))
        row = next(r for r in rows if r["name"] == NAME)
        self.assertEqual((row["role"], row["status"], row["phone"]), ("user", "pending", "+6281234560002"))
        self.assertEqual(row["username"], USER["username"])
        self.user_id = row["id"]
        self.target = f"{USERS}/{self.user_id}"

    def status(self, value):
        response = self.admin.post(self.target + "/status", json={"status":value})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["user"]["status"], value)

    def approved(self):
        self.register()
        self.status("active")
        self.assertEqual(self.user.post(LOGIN, json=USER).status_code, 200)

    def issue(self):
        response = self.admin.post(self.target + "/qr", json={})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["expires_in"], 300)
        self.assertIn("no-store", response.headers["Cache-Control"])
        self.assertRegex(response.json["token"], r"^[A-Za-z0-9_-]{43}$")
        return response.json["token"]

    def test_qr_only_first_admin_and_eligible_employee(self):
        self.assertEqual(self.user.get(QR_ACCESS).status_code, 401)
        self.assertEqual(self.admin.get(QR_ACCESS).json, {"ok":True})
        self.assertIs(self.admin.get(ME).json["user"]["is_primary"], True)
        self.register()
        path = self.target + "/qr"
        self.assertEqual(self.admin.post(path, json={}).status_code, 409)
        self.status("active")
        secondary = dict(ADMIN, username="another_admin", phone="081234560003")
        with redirect_stdout(StringIO()), patch.object(accounts, "getpass", return_value=secondary["password"]):
            accounts.manage_admin(self.folder, "admin", "Admin Dua", secondary["phone"], secondary["username"])
        other = self.app.test_client()
        for client, body in ((other, secondary), (self.user, USER)):
            result = client.post(LOGIN, json=dict(body, is_primary=True, role="admin"))
            self.assertIs(result.json["user"]["is_primary"], False)
            self.assertIs(client.get(ME).json["user"]["is_primary"], False)
            self.assertEqual(client.get(QR_ACCESS).status_code, 403)
            for endpoint in (path, path + "/revoke"):
                self.assertEqual(client.post(endpoint, json={"is_primary":True}).status_code, 403)
        listed = other.get(USERS).json["users"]
        self.assertEqual([u["id"] for u in listed if u["is_primary"]], [self.admin_id])
        for row in listed:
            if row["role"] == "admin":
                url = f"{USERS}/{row['id']}/qr"
                self.assertEqual(self.admin.post(url, json={}).status_code, 403)
                self.assertEqual(self.admin.post(url + "/revoke", json={}).status_code, 403)
        code = self.issue()
        with accounts._db(self.folder, True) as db:
            db.execute("UPDATE accounts SET status='disabled' WHERE id=?", (self.admin_id,))
        self.assertEqual(self.admin.get(QR_ACCESS).status_code, 401)
        self.assertEqual(other.get(QR_ACCESS).status_code, 403)
        self.assertEqual(other.post(path, json={}).status_code, 403)
        self.assertEqual(self.user.post(QR_LOGIN, json={"token":code}).status_code, 401)

    def test_qr_secret_rotation_expiry_and_session_cookie(self):
        self.register()
        self.status("active")
        now = int(accounts.time.time())
        with patch.object(accounts.time, "time", return_value=now):
            old, code = self.issue(), self.issue()
            self.assertNotEqual(old, code)
            self.assertNotIn(code, self.admin.get(USERS).get_data(as_text=True))
            with accounts._db(self.folder) as db:
                saved = db.execute("SELECT digest, expires FROM login_qr").fetchall()
                self.assertEqual([tuple(row) for row in saved], [(accounts._digest(code), now+300)])
            self.assertEqual(self.user.post(QR_LOGIN, json={"token":old}).status_code, 401)
            self.assertEqual(self.user.get(ME, headers={"Authorization":"Bearer "+code}).status_code, 401)
            self.assertEqual(self.user.post(QR_LOGIN, json={"token":code},
                                            headers={"Origin":"https://other.example"}).status_code, 403)
            response = self.user.post(QR_LOGIN, json={"token":code, "remember":True, "id":self.admin_id, "role":"admin"})
            self.assertEqual(response.status_code, 200)
            self.assertNotIn("token", response.json)
            self.assertEqual(response.json["user"]["id"], self.user_id)
            self.assertIs(response.json["user"]["is_primary"], False)
            cookie = response.headers["Set-Cookie"]
            for marker in ("__Host-dathafa=", "HttpOnly", "Secure", "SameSite=Strict", "Path=/"):
                self.assertIn(marker, cookie)
            self.assertNotIn("Max-Age=", cookie)
            self.assertNotIn("Expires=", cookie)
            self.assertNotIn(code, cookie)
            with accounts._db(self.folder) as db:
                self.assertFalse(db.execute("SELECT 1 FROM login_qr").fetchone())
                expiry = db.execute("SELECT expires FROM auth_sessions WHERE account_id=?", (self.user_id,)).fetchone()
                self.assertEqual(expiry[0], now+43200)
            self.assertEqual(self.user.get(ME).json["user"], response.json["user"])
            self.assertEqual(self.user.get(USERS).status_code, 403)
            self.assertEqual(self.app.test_client().post(QR_LOGIN, json={"token":code}).status_code, 401)
            expires = self.issue()
        with patch.object(accounts.time, "time", return_value=now+300):
            self.assertEqual(self.app.test_client().post(QR_LOGIN, json={"token":expires}).status_code, 401)
        with patch.object(accounts.time, "time", return_value=now+43200):
            self.assertEqual(self.user.get(ME).status_code, 401)

    def test_qr_preview_is_read_only_and_rechecks_token(self):
        self.register()
        self.status("active")
        body = {"token":self.issue(), "preview":False, "remember":True}
        endpoint = QR_LOGIN + "/preview"
        for client in (self.user, self.admin):
            preview = client.post(endpoint, json=body)
            self.assertEqual(preview.status_code, 200)
            self.assertEqual(preview.json, {"username":USER["username"]})
            self.assertNotIn("Set-Cookie", preview.headers)
            self.assertIn("no-store", preview.headers["Cache-Control"])
        self.assertIs(self.admin.get(ME).json["user"]["is_primary"], True)
        self.assertEqual(self.user.get(ME).status_code, 401)
        with accounts._db(self.folder) as db:
            self.assertFalse(db.execute("SELECT 1 FROM auth_sessions WHERE account_id=?", (self.user_id,)).fetchone())
        self.assertEqual(self.user.post(QR_LOGIN, json=body).status_code, 200)
        self.assertEqual(self.user.post(endpoint, json=body).status_code, 401)
        new = {"token":self.issue()}
        self.assertEqual(self.user.post(endpoint, json=new).status_code, 200)
        self.status("disabled")
        self.assertEqual(self.user.post(endpoint, json=new).status_code, 401)
        self.assertEqual(self.user.post(QR_LOGIN, json=new).status_code, 401)
        for _ in range(10):
            self.assertEqual(self.user.post(endpoint, json={}).status_code, 401)
        self.assertEqual(self.user.post(endpoint, json={}).status_code, 429)

    def test_qr_concurrent_consumption_and_android_bearer(self):
        self.register()
        self.status("active")
        code = self.issue()

        def redeem(_):
            return self.app.test_client().post(QR_LOGIN, headers={"Origin":ANDROID}, json={"token":code})

        with ThreadPoolExecutor(max_workers=4) as pool:
            results = sorted(pool.map(redeem, range(4)), key=lambda r:r.status_code)
        self.assertEqual([r.status_code for r in results], [200, 401, 401, 401])
        self.assertNotIn("Set-Cookie", results[0].headers)
        bearer = results[0].json["token"]
        self.assertNotEqual(code, bearer)
        who = self.user.get(ME, headers={"Origin":ANDROID, "Authorization":"Bearer "+bearer})
        self.assertEqual(who.json["user"]["id"], self.user_id)
        with accounts._db(self.folder) as db:
            count = db.execute("SELECT COUNT(*) FROM auth_sessions WHERE account_id=?", (self.user_id,)).fetchone()
            self.assertEqual(count[0], 1)

    def test_qr_revoke_disable_change_reset_and_issuer_recovery(self):
        self.approved()
        code = self.issue()
        path = self.target + "/qr"
        self.assertEqual(self.admin.post(path + "/revoke", json={}).json, {"ok":True})
        self.assertEqual(self.user.post(QR_LOGIN, json={"token":code}).status_code, 401)
        code = self.issue()
        self.status("disabled")
        self.assertEqual(self.admin.post(path, json={}).status_code, 409)
        self.status("active")
        self.assertEqual(self.user.post(QR_LOGIN, json={"token":code}).status_code, 401)
        code = self.issue()
        self.assertEqual(self.user.post(LOGIN, json=USER).status_code, 200)
        change = {"current_password":USER["password"], "new_password":"New-for-testing"}
        self.assertEqual(self.user.post("/api/auth/password", json=change).status_code, 200)
        self.assertEqual(self.user.post(QR_LOGIN, json={"token":code}).status_code, 401)
        code = self.issue()
        with redirect_stdout(StringIO()), patch.object(accounts, "getpass", return_value=ADMIN["password"]):
            accounts.manage_admin(self.folder, "reset-admin", phone=ADMIN["phone"])
        self.assertEqual(self.user.post(QR_LOGIN, json={"token":code}).status_code, 401)
        self.assertEqual(self.admin.post(LOGIN, json=ADMIN).status_code, 200)
        code = self.issue()
        self.assertEqual(self.admin.post(self.target + "/reset", json={}).status_code, 200)
        self.assertEqual(self.admin.post(path, json={}).status_code, 409)
        self.assertEqual(self.user.post(QR_LOGIN, json={"token":code}).status_code, 401)

    def test_qr_refuses_promoted_target_and_invalid_attempts_are_limited(self):
        self.register()
        self.status("active")
        code = self.issue()
        with accounts._db(self.folder, True) as db:
            db.execute("UPDATE accounts SET role='admin' WHERE id=?", (self.user_id,))
        for token in [code, None, True, {}, "invalid"] + ["a"*43]*10:
            result = self.user.post(QR_LOGIN, json={"token":token})
            self.assertEqual(result.status_code, 401)
            self.assertEqual(result.json["error"], accounts.INVALID_QR)
        self.assertEqual(self.user.post(QR_LOGIN, json={}).status_code, 429)
        self.assertEqual(self.user.get(ME).status_code, 401)

    def test_admin_only_login_never_claims_legacy_user_or_issues_session(self):
        self.upgrade_legacy()
        admin = self.admin.post(LOGIN, json=dict(ADMIN, admin_only=True, remember=True))
        self.assertIs(admin.json["user"]["is_primary"], True)
        self.assertNotIn("Max-Age=", admin.headers["Set-Cookie"])
        self.assertNotIn("Expires=", admin.headers["Set-Cookie"])
        self.assertEqual(self.admin.post(self.target + "/qr", json={}).status_code, 409)
        blocked = self.user.post(LOGIN, json=dict(USER, admin_only=True, remember=True))
        self.assertEqual(blocked.status_code, 403)
        self.assertNotIn("Set-Cookie", blocked.headers)
        self.assertEqual(self.user.get(ME).status_code, 401)
        with accounts._db(self.folder) as db:
            self.assertIsNone(db.execute("SELECT username FROM accounts WHERE id=?", (self.user_id,)).fetchone()[0])
            self.assertFalse(db.execute("SELECT 1 FROM auth_sessions WHERE account_id=?", (self.user_id,)).fetchone())
        self.assertEqual(self.user.post(LOGIN, json=USER).status_code, 200)
        self.assertEqual(self.user.post(LOGIN, json=dict(USER, admin_only=True)).status_code, 403)

    def test_pending_approval_normalization_and_privilege_boundaries(self):
        for url in (ME, USERS, MONTH, "/api/monthly.xls", "/api/journals"):
            self.assertEqual(self.user.get(url).status_code, 401)
        self.assertEqual(self.user.post(REGISTER, json=dict(USER, name=NAME, phone="12")).status_code, 400)
        self.register()
        duplicate = dict(USER, name=NAME, phone="+62 812-3456-0002", username="other")
        self.assertEqual(self.user.post(REGISTER, json=duplicate).status_code, 409)
        self.assertEqual(self.user.post(LOGIN, json=USER).status_code, 403)
        bad = self.user.post(LOGIN, json=dict(USER, password="not-the-password"))
        unknown = self.user.post(LOGIN, json=dict(USER, phone="081234560003"))
        self.assertEqual((bad.status_code, unknown.status_code), (401, 401))
        self.assertEqual(bad.json, unknown.json)
        self.status("active")
        self.assertEqual(self.user.post(LOGIN, json=dict(USER, phone="6281234560002")).status_code, 200)
        self.assertEqual(self.user.get(USERS).status_code, 403)
        self.assertEqual(self.user.post(self.target + "/reset", json={}).status_code, 403)
        self.assertEqual(self.user.post(self.target + "/status", json={"status":"disabled"}).status_code, 403)
        self.assertEqual(self.admin.post(f"{USERS}/{self.admin_id}/reset", json={}).status_code, 403)
        self.assertEqual(self.admin.post(f"{USERS}/{self.admin_id}/status", json={"status":"disabled"}).status_code, 403)
        with closing(sqlite3.connect(self.folder / "access.sqlite3")) as db:
            stored = db.execute("SELECT password_hash FROM accounts WHERE id=?", (self.user_id,)).fetchone()[0]
        self.assertTrue(stored.startswith("pbkdf2:sha256:"))
        self.assertNotIn(USER["password"], stored)

    def test_cookie_lifetime_origin_and_logout(self):
        for headers in ({"Origin":"https://other.example"}, {"Sec-Fetch-Site":"cross-site"}):
            self.assertEqual(self.admin.post("/api/auth/logout", json={}, headers=headers).status_code, 403)
        self.assertEqual(self.admin.post("/api/auth/logout", data="{}", content_type="text/plain").status_code, 415)
        self.assertEqual(self.admin.get(ME).status_code, 200)
        ids = []
        for remember in (False, True):
            response = self.admin.post(LOGIN, json=dict(ADMIN, remember=remember),
                                       headers={"Origin":"https://dathafa.example"})
            self.assertEqual(response.status_code, 200)
            self.assertNotIn("token", response.json)
            cookie = response.headers["Set-Cookie"]
            for attribute in ("__Host-dathafa=", "HttpOnly", "Secure", "SameSite=Strict", "Path=/"):
                self.assertIn(attribute, cookie)
            self.assertEqual("Max-Age=2592000" in cookie, remember)
            self.assertEqual("Expires=" in cookie, remember)
            ids.append(cookie.split(";", 1)[0].split("=", 1)[1])
        self.assertNotEqual(*ids)
        self.assertIn("no-store", self.admin.get(ME).headers["Cache-Control"])
        self.assertEqual(self.admin.post("/api/auth/logout", json={}).status_code, 200)
        for token in ids:
            self.assertEqual(self.user.get(ME, headers={"Authorization":"Bearer " + token}).status_code, 401)

    def test_contact_formats_and_copied_handle_open_same_admin_session_on_another_phone(self):
        ios = self.app.test_client()
        for value in ("+62\u00a0(0) 812\u20113456\u20110001", "62081234560001",
                      "81234560001", "\u200e＋６２ ８１２ ３４５６ ０００１", "٠٨١٢-٣٤٥٦-٠٠٠١"):
            with self.subTest(phone=value):
                body = dict(ADMIN, phone=value, username="\u00a0@ADMIN.01\u200b ")
                response = ios.post(LOGIN, json=body)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json["user"]["id"], self.admin_id)
                self.assertEqual(ios.get(USERS).status_code, 200)
                self.assertEqual(self.admin.get(USERS).status_code, 200)
        for value in ("+8181234560001", "0812-3456-00x01", "006281234560001", "08123456"):
            with self.assertRaises(accounts.AccountError):
                accounts.normalize_phone(value)

    def test_normalization_never_changes_password_or_accepts_wrong_account(self):
        for fields in (dict(username="@admin.02"), dict(username="ad min.01"),
                       dict(phone="081234560002"), dict(password=ADMIN["password"]+" "),
                       dict(password=ADMIN["password"].lower()), dict(password=ADMIN["password"]+"\u200b")):
            response = self.user.post(LOGIN, json={**ADMIN, **fields})
            self.assertEqual(response.status_code, 401)
            self.assertEqual(response.json["error"], accounts.INVALID_LOGIN)
            self.assertEqual(self.user.get(USERS).status_code, 401)
        self.assertEqual(self.admin.get(USERS).status_code, 200)

    def test_only_primary_admin_can_see_login_diagnostics(self):
        secondary = dict(ADMIN, username="backup_admin", phone="081234560003")
        with redirect_stdout(StringIO()), patch.object(accounts, "getpass", return_value=secondary["password"]):
            accounts.manage_admin(self.folder, "admin", "Admin Dua", secondary["phone"], secondary["username"])
        other = self.app.test_client()
        self.assertEqual(other.post(LOGIN, json=secondary).status_code, 200)
        attempts = [
            (dict(phone="081234560009"), "Pasangan nomor HP"),
            (dict(username="other_name"), "Pasangan nomor HP"),
            (dict(username="＠ ADMIN.01\u2060", phone="+62\u00a0812\u22123456\u20110001",
                  password="Wrong-Secret\u202f2026"), "Kata sandi tidak cocok"),
        ]
        endpoint = "/api/admin/logs?category=login"
        for values, hint in attempts:
            result = self.user.post(LOGIN, json={**ADMIN, **values}, headers={"User-Agent":"iPhone Safari"})
            self.assertEqual(result.status_code, 401)
            self.assertEqual(result.json, {"error":accounts.INVALID_LOGIN})
            self.assertNotIn("Set-Cookie", result.headers)
            private = self.admin.get(endpoint).json["items"][0]
            shared = other.get(endpoint).json["items"][0]
            self.assertEqual(private["id"], shared["id"])
            self.assertIn(hint, private["detail"])
            self.assertEqual(shared["detail"], "iPhone / iPad")
            for entry in (private, shared):
                self.assertNotIn("login_issue", entry)
                self.assertFalse(entry["success"])
        with accounts._db(self.folder) as db:
            logs = str([tuple(r) for r in db.execute("SELECT * FROM activity_log")])
        for value in ("081234560009","other_name","Wrong-Secret",ADMIN["password"],"81234560001"):
            self.assertNotIn(value, logs)
        self.assertEqual(self.user.get(endpoint).status_code, 401)

    def test_android_session_disable_and_revoke(self):
        self.approved()
        native = self.app.test_client()
        origin = {"Origin":ANDROID}
        preflight = native.options(LOGIN, headers=origin)
        self.assertEqual(preflight.headers["Access-Control-Allow-Origin"], ANDROID)
        self.assertIn("Authorization", preflight.headers["Access-Control-Allow-Headers"])
        response = native.post(LOGIN, headers=origin, json=dict(USER, remember=True))
        self.assertNotIn("Set-Cookie", response.headers)
        auth = dict(origin, Authorization="Bearer " + response.json["token"])
        self.assertEqual(native.get(ME, headers=auth).json["user"]["id"], self.user_id)
        self.assertEqual(native.get(USERS, headers=auth).status_code, 403)
        self.status("disabled")
        self.assertEqual(self.user.get(ME).status_code, 401)
        self.assertEqual(native.get(ME, headers=auth).status_code, 401)
        self.assertEqual(native.post(LOGIN, headers=origin, json=USER).status_code, 403)
        self.status("active")
        self.assertEqual(native.get(ME, headers=auth).status_code, 401)
        self.assertEqual(native.post(LOGIN, headers=origin, json=USER).status_code, 200)

    def test_password_recovery_requires_change_and_invalidates_sessions(self):
        self.approved()
        reset = self.admin.post(self.target + "/reset", json={})
        self.assertEqual(reset.json["expires_in"], 900)
        temporary = reset.json["temporary_password"]
        self.assertNotIn(temporary, self.admin.get(USERS).get_data(as_text=True))
        self.assertEqual(self.user.get(ME).status_code, 401)
        self.assertEqual(self.user.post(LOGIN, json=USER).status_code, 401)
        temp_login = dict(USER, password=temporary, remember=True)
        login = self.user.post(LOGIN, json=temp_login)
        self.assertTrue(login.json["user"]["must_change"])
        self.assertNotIn("Max-Age=", login.headers["Set-Cookie"])
        for path in (MONTH, "/api/monthly.xls", "/api/journals"):
            self.assertEqual(self.user.get(path).status_code, 403)
        change = {"current_password":temporary, "new_password":"Changed-Only-For-Test"}
        self.assertEqual(self.user.post("/api/auth/password", json=change).status_code, 200)
        self.assertEqual(self.user.get(ME).status_code, 401)
        self.assertEqual(self.user.post(LOGIN, json=temp_login).status_code, 401)
        result = self.user.post(LOGIN, json=dict(USER,password=change["new_password"]))
        self.assertFalse(result.json["user"]["must_change"])
        self.assertEqual(self.user.get(MONTH).status_code, 200)

    def test_journal_edits_require_admin_and_current_revision(self):
        self.approved()
        original = self.user.get("/api/journals").json
        path = "/api/admin/journals/KOR"
        edit = {"revision":original["revisions"]["KOR"], "changes":{"title":"Rujukan untuk pengujian"}}
        self.assertEqual(self.user.post(path, json=edit).status_code, 403)
        self.assertEqual(self.user.put(path, json=edit).status_code, 403)
        self.assertEqual(self.admin.post(path, json=edit).status_code, 405)
        for changes in ({"url":"javascript:void(0)"}, {"anchors":[]}, {"doi":"invalid"}):
            self.assertEqual(self.admin.put(path, json=dict(edit, changes=changes)).status_code, 400)
        changed = self.admin.put(path, json=edit)
        self.assertEqual(changed.status_code, 200)
        self.assertEqual(self.user.get("/api/journals").json["papers"]["KOR"]["title"], edit["changes"]["title"])
        self.assertEqual(self.admin.put(path, json=edit).status_code, 409)
        reset = self.admin.put(path, json={"revision":changed.json["revisions"]["KOR"], "reset":True})
        self.assertEqual(reset.json, original)

    def test_report_labels_come_from_authenticated_users(self):
        self.approved()
        record = dict(date=self.user.get(MONTH).json["today"], coop="02", bird="T-1", status="sick",
                      case_id="DA-0123ABCD")
        spoof = dict(record, reporter="Forged", reporter_id=self.admin_id)
        self.assertEqual(self.user.post("/api/records", json=spoof).status_code, 403)
        response = self.user.post("/api/reports", json=record)
        self.assertEqual(response.status_code, 201)
        path = "/api/records/" + str(response.json["id"])
        before = self.admin.get(MONTH).json["history"][0]
        self.assertEqual((before["reporter"], before["reporter_id"]), (NAME, self.user_id))
        update = dict(record, previous=before, status="healthy", corrected_by="Forged")
        self.assertEqual(self.user.put(path, json=update).status_code, 403)
        self.assertEqual(self.admin.put(path, json=update).status_code, 200)
        self.assertEqual(self.admin.put(path, json=update).status_code, 409)
        after = self.user.get(MONTH).json["history"][0]
        self.assertEqual((after["reporter"], after["corrected_by"]), (NAME, "Pengelola"))
        self.assertEqual(after["corrected_by_id"], self.admin_id)
        self.assertTrue(self.user.get("/api/monthly.xls").data.startswith(bytes.fromhex("D0CF11E0")))

    def test_new_reports_are_append_only_and_quota_does_not_block_records(self):
        from testproofs import jpeg, encoded
        self.approved()
        day = self.user.get(MONTH).json["today"]
        report = dict(date=day, bird="U-1", coop="1", status="sick", case_id="DA-AA112233")
        for endpoint in ("/api/records", "/api/population"):
            self.assertEqual(self.user.post(endpoint, json=report).status_code, 403)
        for invalid in (dict(id=1),dict(previous={}),dict(reporter="Palsu"),dict(date="2001-01-01"),
                        dict(status=""),dict(coop=""),dict(case_id=""),dict(photo="not-jpeg")):
            self.assertEqual(self.user.post("/api/reports", json={**report, **invalid}).status_code, 400)
        self.assertEqual(self.admin.get(MONTH).json["history"], [])
        blob = jpeg()
        self.app.config["PROOF_QUOTA_BYTES"] = len(blob)
        report["photo"] = encoded(blob)
        sent = self.user.post("/api/reports", json=report)
        self.assertEqual(sent.status_code, 201)
        self.assertTrue(sent.json["photo_saved"])
        key = sent.json["id"]
        self.assertEqual(self.user.post("/api/reports", json=report).status_code, 409)
        newer = dict(report,case_id="DA-AA112234",status="healthy")
        sent = self.user.post("/api/reports", json=newer)
        self.assertEqual(sent.status_code, 201)
        self.assertFalse(sent.json["photo_saved"])
        data = self.user.get(MONTH).json
        self.assertEqual(data["photos"],[key])
        self.assertNotIn("photo_usage",data)
        self.assertEqual(data["totals"]["healthy"],1)
        self.assertEqual(data["totals"]["ever_sick"],1)
        self.assertEqual([r["status"] for r in data["history"]],["healthy","sick"])
        self.assertEqual(self.admin.get(MONTH).json["photo_usage"]["used"],len(blob))
        path = f"/api/reports/{key}/photo"
        self.assertEqual(self.admin.get(path).json["photo"],report["photo"])
        self.assertEqual(self.app.test_client().get(path).status_code,401)
        remove = f"/api/admin/reports/{key}/remove-photo"
        self.assertEqual(self.user.post(remove,json={}).status_code,403)
        self.assertEqual(self.admin.post(remove,json={}).status_code,200)
        self.assertEqual(self.user.get(path).status_code,404)
        self.assertEqual(len(self.admin.get(MONTH).json["history"]),2)

    def test_delete_requires_admin_and_the_latest_record_snapshot(self):
        self.approved()
        item = dict(date=self.user.get(MONTH).json["today"], bird="A-1", coop="12",
                    status="healthy", case_id="DA-01234567")
        key = self.user.post("/api/reports", json=item).json["id"]
        path = f"/api/records/{key}"
        previous = self.admin.get(MONTH).json["history"][0]
        body = {"previous": previous}
        preflight = self.user.options(path, headers={"Origin": ANDROID})
        self.assertIn("DELETE", preflight.headers["Access-Control-Allow-Methods"])
        self.assertEqual(self.app.test_client().delete(path, json=body).status_code, 401)
        self.assertEqual(self.user.delete(path, json=body).status_code, 403)
        self.status("disabled")
        self.assertEqual(self.user.delete(path, json=body).status_code, 401)
        self.assertEqual(self.admin.delete(path, json=body, headers={"Origin":"https://other.example"}).status_code, 403)
        self.assertEqual(self.admin.delete(path, json={}).status_code, 409)
        self.assertEqual(self.admin.put(path, json=dict(item, previous=previous, note="Revisi")).status_code, 200)
        self.assertEqual(self.admin.delete(path, json=body).status_code, 409)
        changed = self.admin.get(MONTH).json["history"][0]
        self.assertEqual(changed["note"], "Revisi")
        self.assertEqual(self.admin.delete(path, json={"previous":changed}).json, {"ok":True,"id":key})
        self.assertEqual(self.admin.get(MONTH).json["totals"]["total"], 0)
        self.assertEqual(self.admin.delete(path, json={"previous":changed}).status_code, 409)

        next_key = self.admin.post("/api/records", json=item).json["id"]
        self.assertGreater(next_key, key)
        row = self.admin.get(MONTH).json["history"][0]
        self.assertEqual(self.admin.delete(f"/api/records/{next_key}", json={"previous":row}).status_code, 200)
        batch = dict(date=item["date"], coop="12", prefix="B", count=2)
        self.assertEqual(self.admin.post("/api/population", json=batch).status_code, 201)
        rows = self.admin.get(MONTH).json["history"]
        self.assertEqual([r["id"] for r in rows], [next_key+2, next_key+1])

    def test_delete_removes_only_selected_photo_and_recomputes_monthly_counts(self):
        from testproofs import jpeg, encoded
        self.approved()
        raw = jpeg()
        item = dict(date=self.user.get(MONTH).json["today"], bird="A-2", coop="12",
                    status="healthy", case_id="DA-11223344", photo=encoded(raw))
        first = self.user.post("/api/reports", json=item).json["id"]
        change = dict(item, case_id="DA-AABBCCDD", status="sick", coop="02")
        last = self.user.post("/api/reports", json=change).json["id"]
        before = self.admin.get(MONTH).json
        self.assertEqual(before["totals"]["sick"], 1)
        self.assertEqual(before["photo_usage"]["used"], 2*len(raw))
        selected, original = before["history"]
        path = f"/api/records/{last}"
        self.assertEqual(self.admin.delete(path, json={"previous":original}).status_code, 409)
        self.assertEqual(self.admin.get(MONTH).json["photo_usage"]["used"], 2*len(raw))
        self.assertEqual(self.admin.delete(path, json={"previous":selected}).status_code, 200)
        after = self.admin.get(MONTH).json
        self.assertEqual(after["photos"], [first])
        self.assertEqual(after["photo_usage"]["used"], len(raw))
        self.assertEqual(after["history"], [original])
        self.assertEqual(after["birds"][0]["coop"], "12")
        self.assertEqual(after["totals"], dict(total=1, healthy=1, sick=0, dead=0, ever_sick=0))
        self.assertEqual(self.user.get(f"/api/reports/{last}/photo").status_code, 404)
        self.assertEqual(self.user.get(f"/api/reports/{first}/photo").json["photo"], item["photo"])
        self.assertEqual(self.admin.delete(f"/api/records/{first}", json={"previous":original}).status_code, 200)
        empty = self.admin.get(MONTH).json
        self.assertEqual(empty["photo_usage"]["used"], 0)
        self.assertEqual(empty["history"], [])
        self.assertEqual(empty["totals"]["total"], 0)
        self.assertEqual(self.user.get(MONTH).json["birds"], [])

    def test_username_required_unique_and_case_insensitive(self):
        missing = dict(phone=USER["phone"], password=USER["password"])
        self.assertEqual(self.user.post(REGISTER, json=dict(missing, name=NAME)).status_code, 400)
        for invalid in (None, "ab", "a" * 31, "a b", "abc!", "École", "Key", 123):
            with self.subTest(username=invalid):
                self.assertEqual(self.user.post(REGISTER, json=dict(USER, name=NAME, username=invalid)).status_code, 400)
        duplicate = dict(USER, name=NAME, username=ADMIN["username"].swapcase())
        self.assertEqual(self.user.post(REGISTER, json=duplicate).status_code, 409)
        self.register()
        self.status("active")
        self.assertEqual(self.user.post(LOGIN, json=missing).status_code, 401)
        wrong = self.user.post(LOGIN, json=dict(USER, username=ADMIN["username"]))
        self.assertEqual(wrong.status_code, 401)
        self.assertEqual(wrong.json, self.user.post(LOGIN, json=dict(USER, password="Bad-password")).json)
        self.assertEqual(self.user.get(ME).status_code, 401)
        result = self.user.post(LOGIN, json=dict(USER, username=USER["username"].swapcase()))
        self.assertEqual(result.json["user"]["username"], USER["username"])
        self.assertEqual(self.user.get(ME).json["user"]["name"], NAME)

    def upgrade_legacy(self):

        self.approved()
        with closing(sqlite3.connect(self.folder / "access.sqlite3")) as db, db:
            db.execute("DROP INDEX account_username")
            db.execute("ALTER TABLE accounts DROP COLUMN username")
        self.app = self.new_app()
        for client in (self.admin, self.user):
            self.assertEqual(client.get(ME).status_code, 401)

    def test_upgrade_username_claim_only_for_verified_active_account(self):
        self.upgrade_legacy()
        rejected = dict(USER, username="Satu", password="Bad-password")
        self.assertEqual(self.user.post(LOGIN, json=rejected).status_code, 401)
        admin = dict(ADMIN, username="satu")
        self.assertEqual(self.admin.post(LOGIN, json=admin).status_code, 200)
        self.status("disabled")
        self.assertEqual(self.user.post(LOGIN, json=dict(USER, username="Disabled")).status_code, 403)
        self.status("active")
        self.assertEqual(self.user.post(LOGIN, json=dict(USER, username="SATU")).status_code, 409)
        self.assertEqual(self.user.get(ME).status_code, 401)
        old = next(row for row in self.admin.get(USERS).json["users"] if row["id"] == self.user_id)
        self.assertIsNone(old["username"])
        person = self.user.post(LOGIN, json=USER).json["user"]
        self.assertEqual((person["id"], person["name"], person["username"]), (self.user_id, NAME, USER["username"]))
        self.new_app()
        self.assertEqual(self.user.get(ME).json["user"], person)
        self.assertEqual(self.app.test_client().post(LOGIN, json=dict(USER, username="NewName")).status_code, 401)
        self.assertEqual(self.user.get(ME).json["user"], person)

    def test_only_one_username_can_be_claimed_in_parallel(self):
        self.upgrade_legacy()

        def attempt(username):
            client = self.app.test_client()
            response = client.post(LOGIN, json=dict(USER, username=username))
            return response.status_code, username

        with ThreadPoolExecutor(max_workers=2) as workers:
            results = sorted(workers.map(attempt, ("first", "second")))
        self.assertEqual([status for status, _ in results], [200, 401])
        self.assertEqual(attempt(results[0][1]), results[0])
        self.assertEqual(attempt(results[1][1]), results[1])

    def test_admin_setup_and_reset_keep_username(self):
        admin = dict(ADMIN, username="Admin_Two", phone="081234560003")
        responses = ["Admin Dua", admin["username"], admin["phone"]]
        with patch("builtins.input", side_effect=responses), redirect_stdout(StringIO()), \
                patch.object(accounts, "getpass", return_value=admin["password"]):
            accounts.manage_admin(self.folder, "admin")
        self.assertEqual(self.user.post(LOGIN, json=admin).status_code, 200)
        admin["password"] = "Reset-Admin-Tests"
        with patch("builtins.input", side_effect=[admin["phone"]]), redirect_stdout(StringIO()), \
                patch.object(accounts, "getpass", return_value=admin["password"]):
            accounts.manage_admin(self.folder, "reset-admin")
        self.assertEqual(self.user.get(ME).status_code, 401)
        response = self.user.post(LOGIN, json=admin)
        self.assertEqual(response.json["user"]["username"], admin["username"])


if __name__ == "__main__":
    unittest.main()
