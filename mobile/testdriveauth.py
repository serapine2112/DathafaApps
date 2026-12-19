from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from teamserver import create_app
from testactivitylog import OWNER, USER, AUTH
from testproofs import encoded, jpeg
from flock import today
import accounts
import driveclient

URL = "/api/admin/drive"
CONNECT = dict(action="connect", password=OWNER["password"], client_id="123-demo.apps.googleusercontent.com",
               client_secret="fake-secret-for-test")


class DriveSettings(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        with patch.object(accounts, "getpass", return_value=OWNER["password"]), redirect_stdout(StringIO()):
            accounts.manage_admin(self.root, "admin", "Pemilik", OWNER["phone"], OWNER["username"])
        self.app = create_app(self.root)
        self.app.config["TESTING"] = True
        self.client = self.app.test_client()
        self.assertEqual(self.client.post(AUTH+"login", json=OWNER).status_code, 200)
        self.exchange = self.enterContext(patch.object(driveclient, "exchange", return_value="mock-refresh"))
        self.folder = self.enterContext(patch.object(driveclient, "folder", return_value="mock-folder"))
        self.enterContext(patch.object(driveclient, "build_opener", side_effect=AssertionError("network")))

    def start(self):
        result = self.client.post(URL, json=CONNECT)
        self.assertEqual(result.status_code, 200, result.text)
        self.assertNotIn(CONNECT["client_secret"], result.text)
        args = parse_qs(urlsplit(result.json["url"]).query)
        self.assertEqual(args["redirect_uri"], ["http://localhost/drive/callback"])
        return dict(action="complete", code="mock-code", state=args["state"][0])

    def connect(self):
        response = self.client.post(URL, json=self.start())
        self.assertEqual(response.status_code, 200, response.text)
        self.assertTrue(response.json["drive_active"])
        return response

    def test_access_and_callback(self):
        guest = self.app.test_client()
        self.assertEqual(guest.get(URL).status_code, 401)
        self.assertEqual(guest.post(AUTH+"register", json=dict(USER, name="Test Worker")).status_code, 201)
        self.client.post("/api/admin/users/2/status", json={"status":"active"})
        self.assertEqual(guest.post(AUTH+"login", json=USER).status_code, 200)
        self.assertEqual(guest.post(URL, json=CONNECT).status_code, 403)
        self.assertEqual(guest.get(URL).status_code, 403)
        self.assertEqual(self.client.post(URL, json=dict(CONNECT, password="incorrect123")).status_code, 403)
        page = guest.get("/drive/callback?code=mock-code&state=mock-state")
        self.assertEqual(page.headers["Referrer-Policy"], "no-referrer")
        self.assertIn("no-store", page.headers["Cache-Control"])
        self.assertNotIn("mock-code", page.text)
        self.assertEqual(guest.get("/drive.json").status_code, 404)
        self.exchange.assert_not_called()

    def test_session_state_and_replay(self):
        body = self.start()
        other = self.app.test_client()
        self.assertEqual(other.post(AUTH+"login", json=OWNER).status_code, 200)
        self.assertEqual(other.post(URL, json=body).status_code, 403)
        self.assertEqual(self.client.post(URL, json=dict(body, state="invalid")).status_code, 403)
        self.exchange.assert_not_called()
        self.assertEqual(self.client.post(URL, json=body).status_code, 200)
        self.assertEqual(self.client.post(URL, json=body).status_code, 403)
        self.exchange.assert_called_once()
        self.assertFalse((self.root/"drive.pending.json").exists())
        for text in (self.client.get(URL).text, self.client.get("/api/admin/logs").text):
            for private in (CONNECT["client_secret"], "mock-refresh", "mock-folder", body["state"]):
                self.assertNotIn(private, text)

    def test_pause_reconnect_and_remove(self):
        self.connect()
        self.assertFalse(self.client.post(URL, json=dict(action="pause")).json["drive_active"])
        self.assertFalse(self.client.get("/api/monthly").json["drive_active"])
        self.folder.side_effect = driveclient.DriveError("Failed")
        self.assertEqual(self.client.post(URL, json=self.start()).status_code, 503)
        self.assertEqual(self.folder.call_args.args[0]["folder_id"], "mock-folder")
        self.assertTrue(self.client.post(URL, json=dict(action="resume")).json["drive_active"])
        self.assertTrue(self.client.get("/api/monthly").json["drive_active"])
        removed = self.client.post(URL, json=dict(action="remove", password=OWNER["password"]))
        self.assertFalse(removed.json["configured"])
        self.assertFalse((self.root/"drive.json").exists())

    def test_no_upload_without_attachment_and_protect_references(self):
        self.connect()
        row = dict(coop="01", date=today(), counts=dict(sick=2), case_id="DA-4321ABCD")
        with patch.object(driveclient, "upload", return_value="mock-file") as upload:
            self.assertEqual(self.client.post("/api/reports", json=row).status_code, 201)
            upload.assert_not_called()
            row.update(photo=encoded(jpeg()), case_id="DA-4321ABCE")
            self.assertTrue(self.client.post("/api/reports", json=row).json["photo_saved"])
            upload.assert_called_once()
        self.assertTrue(self.client.get(URL).json["linked"])
        self.assertEqual(self.client.post(URL, json=dict(action="remove",password=OWNER["password"])).status_code,409)


if __name__ == "__main__":
    unittest.main()
