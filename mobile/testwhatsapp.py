from contextlib import closing, redirect_stdout
from io import BytesIO, StringIO
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from teamserver import create_app
from testactivitylog import OWNER, USER, AUTH
import accounts
import whatsappalerts as wa
from flock import today

PATH = "/api/admin/whatsapp"
SETTINGS = dict(action="save", token="demo-private-not-a-real-token", to="0812-9876-7890",
                sender="123456789101112", password=OWNER["password"], consent=True)


class Alerts(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(TemporaryDirectory()))
        with patch.object(accounts,"getpass",return_value=OWNER["password"]), redirect_stdout(StringIO()):
            accounts.manage_admin(self.folder,"admin","Demo Owner",OWNER["phone"],OWNER["username"])
        self.app = create_app(self.folder)
        self.app.config["TESTING"] = True
        self.admin, self.staff = self.app.test_client(), self.app.test_client()
        self.assertEqual(self.admin.post(AUTH+"login",json=OWNER).status_code,200)
        self.assertEqual(self.staff.post(AUTH+"register",json=dict(USER,name="Test Worker")).status_code,201)
        self.assertEqual(self.admin.post("/api/admin/users/2/status",json={"status":"active"}).status_code,200)
        self.assertEqual(self.staff.post(AUTH+"login",json=USER).status_code,200)
        self.remote = self.enterContext(patch("whatsappalerts.build_opener")).return_value.open
        self.remote.side_effect = lambda *a,**k: BytesIO(b'{"messages":[{"id":"wamid.mock"}]}')
        self.data = dict(date=today(),coop="01",counts=dict(sick=2,dead=1),note="secret note",
                         case_id="DA-1234ABCD")

    def change(self,action,**kw):
        res = self.admin.post(PATH,json=dict(action=action,**kw))
        self.assertEqual(res.status_code,200,res.json)
        self.assertNotIn(SETTINGS["token"],res.text)
        self.assertNotIn("6281298767890",res.text)
        return res.json

    def enable(self):
        self.assertFalse(self.change(**SETTINGS)["active"])
        self.assertTrue(self.change("test")["tested"])
        self.assertTrue(self.change("enable",received=True)["active"])
        self.remote.reset_mock()

    def test_consent_roles_no_secrets(self):
        self.assertEqual(self.app.test_client().get(PATH).status_code,401)
        self.assertEqual(self.staff.get(PATH).status_code,403)
        self.assertEqual(self.staff.post(PATH,json=SETTINGS).status_code,403)
        self.assertEqual(self.admin.post(PATH,json=dict(SETTINGS,consent=False)).status_code,400)
        self.assertEqual(self.admin.post(PATH,json=dict(SETTINGS,password="wrong-password")).status_code,403)
        self.assertEqual(self.admin.post(PATH,json=dict(SETTINGS,sender="../123")).status_code,400)
        self.assertFalse(self.change(**SETTINGS)["tested"])
        self.assertEqual(self.admin.post(PATH,json=dict(action="enable",received=True)).status_code,400)
        self.assertEqual(self.admin.get("/whatsapp.json").status_code,404)
        self.assertEqual(self.admin.post("/api/records",json=self.data).status_code,201)
        self.remote.assert_not_called()
        self.assertTrue(self.change("test")["tested"])
        self.assertNotIn(SETTINGS["token"],self.admin.get("/api/admin/logs").text)
        self.assertFalse(self.change("remove",password=OWNER["password"])["configured"])
        self.assertFalse((self.folder/"whatsapp.json").exists())

    def test_committed_group_report_only_once(self):
        self.enable()
        def observe(req,timeout):
            with closing(sqlite3.connect(self.folder/"kandang.sqlite3", timeout=.1)) as db:
                db.execute("BEGIN IMMEDIATE")
                self.assertEqual(db.execute("SELECT sick,dead FROM record_counts").fetchone(), (2,1))
            return BytesIO(b'{"messages":[{"id":"wamid.mock"}]}')
        self.remote.side_effect = observe
        post = lambda data:self.staff.post("/api/reports",json=data).status_code
        self.assertEqual(post(dict(self.data,counts=dict(sick=-2))),400)
        self.assertEqual(post(dict(self.data,photo="not-a-picture")),400)
        self.remote.assert_not_called()
        self.assertEqual(post(self.data),201)
        self.assertEqual(post(self.data),409)
        self.remote.assert_called_once()
        req = self.remote.call_args.args[0]
        self.assertEqual(req.get_method(),"POST")
        self.assertEqual(req.full_url,f"https://graph.facebook.com/{wa.VERSION}/{SETTINGS['sender']}/messages")
        self.assertEqual(req.get_header("Authorization"),"Bearer "+SETTINGS["token"])
        payload = json.loads(req.data)
        self.assertNotIn("secret note",str(payload))
        self.assertNotIn(USER["username"],str(payload))
        self.assertEqual(payload["to"],"6281298767890")
        self.assertEqual(payload["template"]["language"]["code"],"id")
        parts = payload["template"]["components"][0]["parameters"]
        self.assertEqual(len(parts),4)
        self.assertEqual(parts[0]["text"],"01")
        self.assertEqual(parts[-1]["text"],"sakit baru 2, mati 1")
        sent = self.admin.get(PATH).json["events"][0]
        self.assertFalse(sent["retry"])
        self.assertEqual(self.admin.post(PATH,json=dict(action="retry",id=sent["id"])).status_code,409)
        self.remote.assert_called_once()

    def test_admin_edits_population_and_pause(self):
        self.enable()
        self.assertEqual(self.admin.post("/api/population",json=dict(coop="01",count=12,date=today())).status_code,201)
        self.assertEqual(self.admin.post("/api/records",json=self.data).status_code,201)
        def row():
            return self.admin.get("/api/monthly").json["history"][0]
        path = "/api/records/"+str(row()["id"])
        update = dict(self.data,counts=dict(sick=3),previous=row())
        self.assertEqual(self.admin.put(path,json=update).status_code,200)
        self.assertEqual(self.admin.put(path,json=update).status_code,409)
        self.assertEqual(self.admin.delete(path,json=dict(previous=row())).status_code,200)
        self.assertFalse(self.change("pause")["active"])
        self.assertEqual(self.staff.post("/api/reports",json=self.data).status_code,201)
        self.assertEqual(self.remote.call_count,4)
        self.assertEqual([r["parts"][2].split(" #")[0] for r in self.admin.get(PATH).json["events"]],
                         ["Pembatalan","Koreksi","Catatan baru","Penambahan populasi"])

    def test_timeout_no_duplicate_and_explicit_retry(self):
        self.enable()
        self.remote.side_effect = TimeoutError()
        self.assertEqual(self.staff.post("/api/reports",json=self.data).status_code,201)
        event = self.admin.get(PATH).json["events"][0]
        self.assertTrue(event["retry"])
        self.assertEqual(self.admin.get("/api/monthly").json["totals"]["sick"],2)
        self.remote.assert_called_once()
        self.remote.side_effect = HTTPError("https://graph.facebook.com",400,"error",{},
                                             BytesIO(b'{"error":{"code":132001,"message":"SECRET"}}'))
        failed = self.change("retry",id=event["id"])
        self.assertNotIn("SECRET",str(failed))
        self.assertIn("132001",failed["events"][0]["message"])
        self.remote.side_effect = lambda *a,**k: BytesIO(b'{"messages":[{"id":"wamid.mock"}]}')
        self.assertFalse(self.change("retry",id=event["id"])["events"][0]["retry"])
        self.assertEqual(self.remote.call_count,3)

    def test_configuration_switch_does_not_forward_old_data(self):
        self.enable()
        self.remote.side_effect = TimeoutError()
        self.assertEqual(self.admin.post("/api/records",json=self.data).status_code,201)
        event = self.admin.get(PATH).json["events"][0]
        switched = self.change(**dict(SETTINGS,to="081288885555"))
        self.assertFalse(switched["events"])
        self.assertFalse(switched["active"])
        self.assertEqual(self.admin.post(PATH,json={"action":"retry","id":event["id"]}).status_code,409)
        self.remote.assert_called_once()


if __name__=="__main__":
    unittest.main()
