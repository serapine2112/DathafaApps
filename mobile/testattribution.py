from contextlib import closing
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from flask import Flask, g
import xlrd

HERE = Path(__file__).resolve().parent
ROOT = next(path for path in (HERE / "desktop", HERE, HERE.parent) if (path / "flock.py").is_file())
sys.path.insert(0, str(ROOT))
from flock import flock


class AttributionTests(unittest.TestCase):
    staff = dict(id=12, name="Budi", phone="081234561234", role="user")
    admin = dict(id=45, name="Sari", phone="081234565678", role="admin")
    record = dict(date="2024-02-05", bird="K01-0001", coop="01", status="sick", note="=1+1")
    forged = dict(reporter="Palsu", reporter_id=111, corrected_by="Palsu", corrected_by_id=111, role="admin")

    def setUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory())) / "test.sqlite3"
        self.day = self.enterContext(patch('flock.today',return_value='2024-02-05'))
        self.user = self.staff
        app = Flask(__name__)
        app.config.update(TESTING=True, FLOCK_DB=self.path)
        app.register_blueprint(flock)

        @app.before_request
        def identity():
            if self.user:
                g.user = self.user

        self.client = app.test_client()

    def report(self, month="2024-02"):
        return self.client.get("/api/monthly?month=" + month).get_json()

    def verify_excel(self, expected):
        response = self.client.get("/api/monthly.xls?month=2024-02")
        self.assertEqual(response.status_code, 200)
        book = xlrd.open_workbook(file_contents=response.data)
        for title in ("Status ayam", "Riwayat"):
            sheet = book.sheet_by_name(title)
            self.assertEqual(sheet.row_values(3)[7:], ["Pelapor", "Dikoreksi oleh"])
            self.assertEqual(sheet.row_values(4)[7:], expected)
            cells = [cell.value for row in sheet.get_rows() for cell in row]
            self.assertNotIn(self.staff["phone"], cells)
            self.assertNotIn(self.admin["phone"], cells)
            self.assertNotIn("Palsu", cells)

    def test_non_admin_cannot_correct_or_forge_names(self):
        self.assertEqual(self.client.post("/api/records", json=self.record).status_code,403)
        report = dict(self.record, case_id="DA-1234ABCD")
        for invalid in (self.record, dict(report, date="2024-02-04"), dict(report, id=1),
                        dict(report, photo='not-jpeg'), dict(report, **self.forged)):
            self.assertEqual(self.client.post("/api/reports", json=invalid).status_code, 400)
        self.assertEqual(self.report()["history"], [])
        resp = self.client.post("/api/reports", json=report)
        self.assertEqual(self.client.post("/api/reports", json=report).status_code,409)
        self.assertEqual(resp.status_code, 201)
        path = "/api/records/" + str(resp.json["id"])
        change = dict(self.record, status="healthy", **self.forged)
        self.assertEqual(self.client.put(path, json=change).status_code, 403)
        before = self.report()["history"][0]
        self.assertEqual(before["status"], "sick")
        self.assertEqual((before["reporter"], before["reporter_id"]), ("Budi", 12))
        self.assertIsNone(before["corrected_by"])
        with closing(sqlite3.connect(self.path)) as db:
            db.row_factory = sqlite3.Row
            self.assertEqual(before, dict(db.execute("SELECT * FROM records").fetchone()))
        self.user = self.admin
        self.assertEqual(self.client.put(path, json=change).status_code, 200)
        self.day.return_value = '2024-03-01'
        for row in [self.report()["history"][0], self.report()["birds"][0], self.report("2024-03")["birds"][0]]:
            self.assertEqual((row["reporter"], row["reporter_id"]), ("Budi", 12))
            self.assertEqual((row["corrected_by"], row["corrected_by_id"]), ("Sari", 45))
            self.assertEqual(row["status"], "healthy")
        self.verify_excel(["Budi", "Sari"])

    def test_group_registration_is_attributed_to_creator(self):
        data = dict(date="2024-02-01", prefix="K01", coop="01", count=3, **self.forged)
        self.assertEqual(self.client.post("/api/population", json=data).status_code, 403)
        self.user = self.admin
        self.assertEqual(self.client.post("/api/population", json=data).status_code, 201)
        rows = self.report()["history"]
        self.assertEqual(len(rows), 3)
        self.assertTrue(all((r["reporter"], r["reporter_id"]) == ("Sari", 45) for r in rows))
        self.verify_excel(["Sari", ""])

    def test_existing_records_are_preserved_and_never_claimed_by_admin(self):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.executescript("""
                CREATE TABLE records(id INTEGER PRIMARY KEY, date TEXT, bird TEXT, coop TEXT,
                                     status TEXT, note TEXT, case_id TEXT);
                INSERT INTO records VALUES (7,'2024-02-05','K01-0001','01','sick','Lama','DA-AABBCCDD');
            """)
        row = self.report()["history"][0]
        self.assertIsNone(row["reporter"])
        self.assertEqual(row["note"], "Lama")
        self.verify_excel(["Data lama", ""])
        self.user = self.admin
        self.assertEqual(self.client.put("/api/records/7", json=self.record).status_code, 200)
        self.assertEqual(self.report()["history"][0]["case_id"], "DA-AABBCCDD")
        self.verify_excel(["Data lama", "Sari"])

    def test_desktop_without_accounts(self):
        self.user = None
        resp = self.client.post("/api/records", json=self.record)
        self.assertEqual(resp.status_code, 201)
        path = "/api/records/" + str(resp.json["id"])
        self.assertEqual(self.client.put(path, json=self.record).status_code, 200)
        self.verify_excel(["Desktop lokal", "Desktop lokal"])


if __name__ == "__main__":
    unittest.main()
