from contextlib import closing, redirect_stdout
from datetime import datetime, timedelta
from io import StringIO
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch

from teamserver import create_app
import accounts
import activitylog as log
import devices
from flock import today

AUTH = "/api/auth/"
URL = "/api/admin/logs"
DEVICES = "/api/admin/devices"
HEARTBEAT = "/api/me/device"
OWNER = dict(phone="081987650001", username="owner_demo", password="Owner-Example-2026")
USER = dict(phone="081987650002", username="staff_01", password="Employee-Example-2026")


class HistoryTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(TemporaryDirectory()))
        self.db = self.folder / "access.sqlite3"
        with patch.object(accounts,"getpass",return_value=OWNER["password"]), redirect_stdout(StringIO()):
            accounts.manage_admin(self.folder,"admin","Owner Test",OWNER["phone"],OWNER["username"])
        self.app = create_app(self.folder)
        self.app.config["TESTING"] = True
        self.owner = self.app.test_client()
        self.user = self.app.test_client()
        self.assertEqual(self.owner.post(AUTH+"login",json=OWNER).status_code,200)
        self.assertEqual(self.user.post(AUTH+"register",json=dict(USER,name="User Test")).status_code,201)
        users = self.owner.get("/api/admin/users").json["users"]
        self.path = "/api/admin/users/" + str(next(u["id"] for u in users if u["role"]=="user"))
        self.assertEqual(self.owner.post(self.path+"/status",json={"status":"active"}).status_code,200)

    def rows(self,**params):
        response = self.owner.get(URL,query_string=params)
        self.assertEqual(response.status_code,200)
        self.assertIn("no-store",response.headers["Cache-Control"])
        return response.json["items"]

    def sessions(self):
        response = self.owner.get(DEVICES)
        self.assertEqual(response.status_code,200)
        self.assertIn("no-store",response.headers["Cache-Control"])
        self.assertEqual(response.json["online_seconds"],120)
        return response.json["devices"]

    def test_multi_device_role_filters_and_logout(self):
        self.assertEqual(self.user.get(DEVICES).status_code,401)
        self.assertEqual(self.user.post(HEARTBEAT,json={}).status_code,401)
        device=dict(label="HP Sari",platform="Android",browser="Chrome",model="Pixel 8 Pro",
                    id="forged",role="admin",current=True,last_seen=1,ua="NoRawFields")
        login=self.user.post(AUTH+"login",json=dict(USER,device=device))
        self.assertEqual(login.status_code,200)
        self.assertEqual(self.user.get(DEVICES).status_code,403)
        self.assertEqual(self.user.get(URL+"?role=admin").status_code,403)
        self.assertEqual(self.user.post(HEARTBEAT,json={"user_id":0,"label":"Wrong"}).status_code,409)
        self.assertEqual(self.user.post(HEARTBEAT,json={"label":"<svg>"}).status_code,400)
        other=self.app.test_client()
        token=self.owner.post(self.path+"/qr",json={}).json["token"]
        self.assertEqual(other.post(AUTH+"qr",json={"token":token,"device":{"label":"iPhone Sari"}},
                                    headers={"User-Agent":"(iPhone; NoRawDetails) Safari/605.1"}).status_code,200)
        sessions=self.sessions()
        self.assertEqual(len(sessions),3)
        self.assertEqual(len({d["id"] for d in sessions}),3)
        me,=[d for d in sessions if d["current"]]
        self.assertEqual(me["role"],"admin")
        phones={d["device"]:d for d in sessions if d["role"]=="user"}
        phone=phones["HP Sari"]
        ios=phones["iPhone Sari"]
        self.assertEqual((ios["platform"],ios["browser"]),("iPhone","Safari"))
        self.assertEqual((phone["model"],phone["browser"]),("Pixel 8 Pro","Chrome"))
        self.assertEqual(phone["username"],USER["username"])
        self.assertTrue(phone["online"] and phone["last_seen"]>1)
        self.assertNotEqual(phone["id"],"forged")
        self.assertTrue(devices.PUBLIC_ID.fullmatch(phone["id"]))
        self.assertEqual(self.user.post("/api/activity/export",json={"device":"other"}).status_code,200)
        self.assertEqual(self.user.post(AUTH+"logout",json={}).status_code,200)
        self.assertNotIn(phone["id"],{d["id"] for d in self.sessions()})
        logs=self.rows(device=phone["id"],role="user")
        self.assertEqual([d["action"] for d in logs],["Keluar","Minta ekspor Excel di perangkat","Masuk manual"])
        self.assertTrue(all(d["device"]=="HP Sari" and d["actor"]==USER["username"] for d in logs))
        self.assertEqual(self.rows(device=phone["id"],role="admin"),[])
        self.assertEqual(self.rows(device=ios["id"])[0]["action"],"Masuk dengan QR")
        self.assertTrue(all(d["role"]=="admin" for d in self.rows(role="admin")))
        for args in ({"role":"manager"},{"device":"a' OR 1=1"},{"device":"a"*64}):
            self.assertEqual(self.owner.get(URL,query_string=args).status_code,400)
        raw=str(sessions)+str(self.rows())
        for value in ("NoRawFields","NoRawDetails",token,"digest","password","8198765000","forged"):
            self.assertNotIn(value,raw)
        with closing(sqlite3.connect(self.db)) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM session_devices").fetchone()[0],2)
            for (digest,) in db.execute("SELECT digest FROM auth_sessions"):
                self.assertNotIn(digest,raw)
        self.owner.post(self.path+"/status",json={"status":"disabled"})
        self.assertEqual(len(self.sessions()),1)
        self.assertEqual(other.post(HEARTBEAT,json={}).status_code,401)

    def test_presence_server_time_expiry_and_label_changes(self):
        now=int(time.time())
        with patch.object(time,"time",return_value=now):
            login=self.user.post(AUTH+"login",json=USER,headers={"User-Agent":
                "Mozilla/5.0 (Linux; Android 13; SM-A326B Build/TEST; wv) Chrome/114.0 Mobile Safari/537.36"})
            self.assertEqual(login.status_code,200)
            uid=login.json["user"]["id"]
            current=next(x for x in self.sessions() if not x["current"])
            self.assertEqual(current["browser"],"Android WebView")
            self.assertEqual(current["device"],"SM-A326B")
            self.assertEqual(current["last_seen"],now)
            self.assertEqual(current["started"],now)
        with patch.object(time,"time",return_value=now+8):
            self.user.get("/api/me")
            self.assertEqual(next(x["last_seen"] for x in self.sessions() if not x["current"]),now)
        with patch.object(time,"time",return_value=now+121):
            self.assertFalse(next(x["online"] for x in self.sessions() if not x["current"]))
            preview=self.user.post(HEARTBEAT,json={"user_id":uid,"label":"  Ayam  01 ","last_seen":2})
            self.assertEqual(preview.json["device"]["device"],"Ayam 01")
            fresh=next(x for x in self.sessions() if not x["current"])
            self.assertEqual(fresh["last_seen"],now+121)
            self.assertEqual(fresh["expires"],current["expires"])
            self.assertEqual(fresh["id"],current["id"])
            self.assertTrue(fresh["online"])
            self.assertEqual(self.rows(device=fresh["id"])[0]["action"],"Ubah nama perangkat")
            self.user.post(HEARTBEAT,json={"label":"Ayam 01"})
            self.user.post(HEARTBEAT,json={})
            self.assertEqual(len(self.rows(device=fresh["id"])),2)
            self.user.post("/api/activity/export",json={})
            self.assertEqual(self.rows(device=fresh["id"])[0]["device"],"Ayam 01")
            self.assertEqual(self.rows(device=fresh["id"])[-1]["device"],"SM-A326B")
            cleared=self.user.post(HEARTBEAT,json={"label":""})
            self.assertEqual(cleared.json["device"]["device"],"SM-A326B")
            self.assertEqual(self.rows(device=fresh["id"])[0]["action"],"Hapus nama perangkat")
        with closing(sqlite3.connect(self.db)) as db,db:
            db.execute("UPDATE auth_sessions SET expires=? WHERE account_id=?",(now,uid))
        self.assertEqual(len(self.sessions()),1)
        self.assertEqual(self.user.post(HEARTBEAT,json={}).status_code,401)

    def test_migration_keeps_prior_logs_and_authentication(self):
        self.user.post(AUTH+"login",json=USER)
        with closing(sqlite3.connect(self.db)) as db,db:
            db.executescript("""
                DROP TABLE session_devices;
                DROP TABLE activity_log;
                CREATE TABLE activity_log(id INTEGER PRIMARY KEY AUTOINCREMENT, stamp INTEGER NOT NULL,
                    category TEXT NOT NULL, action TEXT NOT NULL, success INTEGER NOT NULL,
                    actor TEXT, target TEXT, detail TEXT NOT NULL);
            """)
            db.execute("INSERT INTO activity_log VALUES(1,?,'login','Masuk manual',1,'staff_01',NULL,'')",
                       (int(time.time()),))
        create_app(self.folder)
        create_app(self.folder)
        self.assertEqual(len(self.sessions()),2)
        prior=next(d for d in self.sessions() if not d["current"])
        self.assertFalse(prior["online"])
        self.assertIsNone(prior["last_seen"])
        self.assertIsNone(prior["started"])
        self.assertIsNone(self.rows()[0]["device_id"])
        self.assertEqual(self.user.get("/api/me").status_code,200)
        new=next(d for d in self.sessions() if not d["current"])
        self.assertEqual(new["id"],prior["id"])
        self.assertTrue(new["online"])

    def test_access_filters_username_and_privacy(self):
        self.assertEqual(self.user.get(URL).status_code,401)
        for credentials in (dict(USER,password="NotThePassword"),dict(USER,username="fakeData_895")):
            self.assertEqual(self.user.post(AUTH+"login",json=credentials).status_code,401)
        self.assertEqual(self.user.post(AUTH+"login",json=USER,headers={"User-Agent":"iPhone NoRawDetails"}).status_code,200)
        self.assertEqual(self.user.get(URL).status_code,403)
        self.assertEqual(self.user.post(URL,json={}).status_code,403)
        self.assertEqual(self.owner.post(URL,json={}).status_code,405)
        rows=self.rows(category="login",username="@STAFF_")
        self.assertEqual([r["success"] for r in rows],[1,0])
        self.assertEqual(rows[0]["detail"],"iPhone / iPad")
        self.assertIsNone(rows[1]["actor"])
        self.assertEqual(rows[1]["target"],USER["username"])
        self.assertEqual(self.user.post(AUTH+"logout",json={}).status_code,200)
        self.assertEqual(self.rows(category="login")[0]["action"],"Keluar")
        status=self.rows(category="username",username="staff_01")
        self.assertEqual([r["action"] for r in status],["Setujui akun","Daftar akun"])
        self.assertEqual(status[0]["actor"],OWNER["username"])
        self.assertEqual(status[0]["target"],USER["username"])
        token=self.owner.post(self.path+"/qr",json={}).json["token"]
        self.assertEqual(self.user.post(AUTH+"qr",json={"token":token}).status_code,200)
        self.assertEqual(self.rows(category="login")[0]["action"],"Masuk dengan QR")
        temp=self.owner.post(self.path+"/reset",json={}).json["temporary_password"]
        text=str(self.rows())
        for value in (token,temp,USER["password"],OWNER["password"],"NotThePassword","NoRawDetails",
                      "fakeData_895","8198765000","token","password_hash","digest","phone"):
            self.assertNotIn(value,text)
        for params in ({"category":"evil"},{"date":"2026-02-29"},{"username":"%"},{"before":"0"},
                       {"before":"9"*30},{"date":"2026-02-01T00:00"}):
            self.assertEqual(self.owner.get(URL,query_string=params).status_code,400)

    def test_shared_records_no_payload_or_polling(self):
        self.user.post(AUTH+"login",json=USER)
        note="Do not log this observation"
        data=dict(date=today(),bird="U-1",coop="01",case_id="DA-01234567",note=note,status="sick")
        self.assertEqual(self.user.post("/api/reports",json=data).status_code,201)
        self.assertEqual(self.user.post("/api/records",json=data).status_code,403)
        self.user.get("/api/monthly")
        self.user.get("/api/me")
        self.user.get("/api/journals")
        self.assertEqual(self.user.post("/api/activity/export",json={"actor":"owner_demo"}).status_code,200)
        rows = self.rows(category="activity")
        self.assertEqual([r["success"] for r in rows],[1,0,1])
        self.assertEqual(rows[2]["detail"],"Catatan #1")
        self.assertEqual(rows[2]["action"],"Kirim laporan")
        self.assertTrue(all(r["actor"]=="staff_01" for r in rows))
        self.assertNotIn(note,str(rows))
        self.assertNotIn("DA-01234567",str(rows))
        create_app(self.folder)
        self.assertEqual(self.rows(category="activity"),rows)

    def test_wib_cutoff_cursor_and_retention(self):
        midnight=datetime.now(log.WIB).replace(hour=0,minute=0,second=0,microsecond=0)-timedelta(days=2)
        with closing(sqlite3.connect(self.db)) as db,db:
            for offset in (-1,0,86399,86400):
                with patch.object(time,"time",return_value=int(midnight.timestamp())+offset):
                    log.record(db,"activity","test",actor="midnight",detail=str(offset))
            for i in range(32):
                log.record(db,"activity","test",actor="page",detail=str(i))
        self.assertEqual([r["detail"] for r in self.rows(date=midnight.date().isoformat())],["86399","0"])
        first=self.owner.get(URL+"?username=page").json
        self.assertEqual(len(first["items"]),log.PAGE)
        with closing(sqlite3.connect(self.db)) as db,db:
            log.record(db,"activity","later",actor="page")
        second=self.rows(username="page",before=first["next_before"])
        self.assertEqual([r["detail"] for r in first["items"]+second],list(map(str,reversed(range(32)))))
        with closing(sqlite3.connect(self.db)) as db,db,patch.object(log,"MAX_ROWS",3):
            log.record(db,"activity","test",actor="last")
            self.assertEqual(db.execute("SELECT count(*) FROM activity_log").fetchone()[0],3)
            db.execute("UPDATE activity_log SET stamp=1")
            log.record(db,"activity","test",actor="preserved")
        self.assertEqual([r["actor"] for r in self.rows()],["preserved"])


if __name__ == "__main__":
    unittest.main()
