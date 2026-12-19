from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from flask import Flask, g

import driveclient
from testproofs import encoded, jpeg
from flock import database, flock, get_record
from proofs import drive_linked, drive_usage, install_proofs


class DriveProofTests(unittest.TestCase):
    owner = dict(id=1, role="user", name="Pelapor")
    other = dict(id=2, role="user", name="Petugas")
    admin = dict(id=3, role="admin", name="Admin")
    primary = dict(id=4, role="admin", name="Utama", is_primary=True)
    photo = "/api/reports/1/photo"
    remove = "/api/admin/reports/1/remove-photo"
    cleanup = "/api/admin/drive/cleanup"
    date = "2026-01-02"

    def setUp(self):
        folder = Path(self.enterContext(TemporaryDirectory()))
        self.raw = jpeg()
        self.blob = encoded(self.raw)
        self.config = dict(active=True, folder_id="private-folder", refresh_token="example-token")
        self.user = self.owner
        self.enterContext(patch("flock.today", return_value=self.date))
        self.upload = self.enterContext(patch.object(driveclient, "upload", return_value="private-photo"))
        self.download = self.enterContext(patch.object(driveclient, "download", return_value=self.raw))
        self.delete = self.enterContext(patch.object(driveclient, "remove"))
        app = self.app = Flask(__name__)
        app.config.update(TESTING=True, FLOCK_DB=folder / "test.sqlite3", DRIVE_CONFIG=lambda: self.config,
                          FLOCK_REQUIRE_PREVIOUS=True, PROOF_QUOTA_BYTES=1)
        app.register_blueprint(flock)
        install_proofs(app)

        @app.before_request
        def identify():
            g.user = self.user

        self.client = app.test_client()

    def submit(self, case="DA-1234ABCD", expected=201, **changes):
        data = dict(case_id=case, date=self.date, coop="01", counts={"sick": 2}, photo=self.blob)
        data.update(changes)
        response = self.client.post("/api/reports", json=data)
        self.assertEqual(response.status_code, expected, response.get_data(as_text=True))
        return response.json

    def month(self):
        response = self.client.get("/api/monthly")
        self.assertEqual(response.status_code, 200)
        for hidden in ("private-photo", "private-folder", "example-token", self.blob):
            self.assertNotIn(hidden, response.get_data(as_text=True))
        return response.json

    def test_only_references_in_storage_and_restricted_fetch(self):
        saved = self.submit()
        self.assertEqual(saved, dict(id=1, photo_saved=True, photo_storage="drive"))
        self.upload.assert_called_once_with(self.config, self.raw)
        self.submit(expected=409)
        self.assertEqual(self.upload.call_count, 1)
        with self.app.app_context(), database() as db:
            self.assertTrue(drive_linked(db))
            self.assertFalse(db.execute("SELECT 1 FROM sqlite_master WHERE name='record_proofs'").fetchone())
            self.assertNotIn(self.raw, self.app.config["FLOCK_DB"].read_bytes())
        monthly = self.month()
        self.assertNotIn("photo_usage", monthly)
        self.assertEqual(monthly["photos"], [1])
        self.user = self.other
        self.assertEqual(self.month()["photos"], [])
        self.assertEqual(self.client.get(self.photo).status_code, 403)
        self.assertEqual(self.client.post(self.remove, json={}).status_code, 403)
        self.user = None
        self.assertEqual(self.client.get(self.photo).status_code, 401)
        self.download.assert_not_called()
        self.delete.assert_not_called()
        for self.user in (self.owner, self.admin):
            response = self.client.get(self.photo)
            self.assertEqual(response.json, {"photo": self.blob})
            self.assertIn("no-store", response.headers["Cache-Control"])
        self.download.assert_called_with(self.config, "private-photo")
        self.assertEqual(self.month()["photo_usage"], dict(
            used=0, limit=1, drive_active=True, drive_used=len(self.raw), drive_count=1, drive_pending=0))

    def test_paused_drive_and_legacy_local_photos(self):
        self.app.config["PROOF_QUOTA_BYTES"] = len(self.raw)
        self.config["active"] = False
        self.assertTrue(self.submit()["photo_saved"])
        self.assertFalse(self.submit("DA-1234ABCE")["photo_saved"])
        self.upload.assert_not_called()
        self.config["active"] = True
        self.assertTrue(self.submit("DA-1234ABCF")["photo_saved"])
        self.assertEqual(self.client.get(self.photo).json["photo"], self.blob)
        self.download.assert_not_called()
        self.config["active"] = False
        self.assertEqual(self.client.get("/api/reports/3/photo").json["photo"], self.blob)
        self.user = self.admin
        monthly = self.month()
        self.assertEqual(set(monthly["photos"]), {1, 3})
        self.assertEqual(monthly["photo_usage"]["used"], len(self.raw))
        self.assertFalse(monthly["photo_usage"]["drive_active"])
        self.assertEqual(self.client.post(self.remove, json={}).status_code, 200)
        self.delete.assert_not_called()

    def test_upload_error_keeps_report_without_silent_local_copy(self):
        self.app.config["PROOF_QUOTA_BYTES"] = 100000
        self.upload.side_effect = driveclient.DriveError("Ruang Drive penuh.")
        result = self.submit()
        self.assertEqual(result, dict(id=1, photo_saved=False, photo_storage="drive", photo_error="Ruang Drive penuh."))
        self.assertEqual(self.month()["totals"]["sick"], 2)
        self.assertEqual(self.month()["photos"], [])
        with self.app.app_context(), database() as db:
            self.assertFalse(drive_linked(db))
            self.assertFalse(db.execute("SELECT 1 FROM sqlite_master WHERE name='record_proofs'").fetchone())

    def test_reject_wrong_folder_or_modified_media(self):
        self.submit()
        self.config["folder_id"] = "different-folder"
        self.assertEqual(self.client.get(self.photo).status_code, 503)
        self.download.assert_not_called()
        self.config["folder_id"] = "private-folder"
        self.download.return_value = self.raw[:10] + b"different" + self.raw[19:]
        self.assertEqual(self.client.get(self.photo).status_code, 503)
        self.download.side_effect = driveclient.DriveError("Berkas tidak ditemukan.")
        self.assertEqual(self.client.get(self.photo).json, dict(error="Berkas tidak ditemukan."))

    def test_no_remote_operations_before_commit_or_after_rollback(self):
        self.submit(expected=400, photo="broken")
        self.app.config["FLOCK_NOTIFY"] = Mock(side_effect=OSError("simulated rollback"))
        with self.assertLogs(self.app.logger, level="ERROR"):
            self.submit(expected=503)
        self.upload.assert_not_called()
        self.assertFalse(self.month()["history"])
        del self.app.config["FLOCK_NOTIFY"]
        self.submit()
        previous = self.month()["history"][0]
        self.user = self.admin
        self.assertEqual(self.client.delete("/api/records/1", json={}).status_code, 409)
        self.client.post("/api/records", json=dict(date=self.date, coop="01", counts={"recovered": 1}))
        deleted = self.client.delete("/api/records/1", json=dict(previous=previous))
        self.assertEqual(deleted.status_code, 400)
        self.delete.assert_not_called()
        self.assertEqual(self.month()["photos"], [1])
        self.assertEqual(self.month()["photo_usage"]["drive_pending"], 0)

    def test_deferred_cleanup_is_primary_only(self):
        self.submit()
        previous = self.month()["history"][0]
        self.user = self.admin
        self.delete.side_effect = driveclient.DriveError("Koneksi terputus.")
        response = self.client.delete("/api/records/1", json=dict(previous=previous))
        self.assertTrue(response.json["photo_pending"])
        self.assertFalse(self.month()["history"])
        self.assertEqual(self.month()["photo_usage"]["drive_pending"], 1)
        self.assertEqual(self.client.get(self.photo).status_code, 404)
        with self.app.app_context(), database() as db:
            self.assertTrue(drive_linked(db))
        self.client.options("/api/records/1")
        self.client.options(self.remove)
        for self.user in (self.owner, self.admin):
            self.assertEqual(self.client.post(self.cleanup, json={}).status_code, 403)
        self.user = self.primary
        self.assertEqual(self.client.post(self.cleanup, json={"file_id": "arbitrary"}).status_code, 400)
        self.delete.assert_called_once_with(self.config, "private-photo")
        self.assertEqual(self.client.post(self.cleanup, json={}).status_code, 503)
        self.delete.side_effect = None
        self.config["active"] = False
        self.assertEqual(self.client.post(self.cleanup, json={}).json["usage"]["drive_pending"], 0)
        with self.app.app_context(), database() as db:
            self.assertFalse(drive_linked(db))
        self.assertEqual(self.delete.call_count, 3)

    def test_remove_photo_keeps_flock_record(self):
        self.submit()
        self.user = self.admin
        response = self.client.post(self.remove, json={})
        self.assertTrue(response.json["ok"])
        self.assertEqual(response.json["usage"]["drive_pending"], 0)
        self.delete.assert_called_once_with(self.config, "private-photo")
        self.assertEqual(self.month()["totals"]["sick"], 2)
        self.assertEqual(self.month()["photos"], [])
        self.assertEqual(self.client.post(self.remove, json={}).status_code, 404)

    def test_report_removed_during_upload(self):
        def concurrent_delete(config, raw):
            with database(write=True) as db:
                self.assertTrue(drive_linked(db))
                self.assertEqual(drive_usage(db)["drive_count"], 0)
                self.assertEqual(get_record(db, 1)["coop"], "01")
                db.execute("DELETE FROM records WHERE id=1")
            return "private-photo"

        self.upload.side_effect = concurrent_delete
        self.assertFalse(self.submit()["photo_saved"])
        self.delete.assert_called_once_with(self.config, "private-photo")
        with self.app.app_context(), database() as db:
            self.assertFalse(drive_linked(db))


if __name__ == "__main__":
    unittest.main()
