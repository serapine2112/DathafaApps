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
sys.path.insert(0, str(next(p for p in [HERE / "desktop", HERE.parent] if (p / "flock.py").is_file())))
from flock import flock


class GroupTests(unittest.TestCase):
    def setUp(self):
        self.db = Path(self.enterContext(TemporaryDirectory())) / "test.sqlite3"
        self.enterContext(patch("flock.today", return_value="2024-02-10"))
        self.user = dict(id=19, name="Pengelola", role="admin")
        self.sent = []

        def enqueue(db, action, row):
            self.assertTrue(db.in_transaction)
            self.sent.append((action, row["id"], row["coop"], row["date"], row.get("counts")))

        app = Flask(__name__)
        app.config.update(TESTING=True, FLOCK_DB=self.db, FLOCK_REQUIRE_PREVIOUS=True, FLOCK_NOTIFY=enqueue)
        app.register_blueprint(flock)

        @app.before_request
        def identify():
            g.user = self.user

        self.client = app.test_client()

    @staticmethod
    def entry(day="2024-02-10", coop="01", **counts):
        return dict(coop=coop, date=day, counts=counts)

    def post(self, path, body, expected=201):
        response = self.client.post("/api/" + path, json=body)
        self.assertEqual(response.status_code, expected, response.get_data(as_text=True))
        return response.json

    def month(self, month="2024-02", coop=""):
        result = self.client.get("/api/monthly", query_string={"month": month, "coop": coop})
        self.assertEqual(result.status_code, 200, result.get_data(as_text=True))
        return result.json

    def numbers(self, month="2024-02", coop=""):
        total = self.month(month, coop)["totals"]
        return tuple(total[key] for key in ("healthy", "sick", "dead", "total", "ever_sick"))

    def test_group_is_one_row_and_rolls_forward(self):
        size = 1_000_000
        result = self.post("population", dict(date="2023-12-31", coop="01", count=size))
        self.assertEqual(result, {"count": size, "id": 1})
        self.post("records", self.entry("2024-01-01", sick=5, dead=1))
        self.post("records", self.entry("2024-01-31", recovered=2, dead=1, dead_sick=1))
        self.post("records", self.entry(sick=1, dead=2, dead_sick=1))
        self.assertEqual(self.numbers("2024-01"), (size-4, 2, 2, size, 5))
        self.assertEqual(self.numbers(), (size-6, 2, 2, size-2, 1))
        self.assertEqual(len(self.month("2023-12")["history"]), 1)
        with closing(sqlite3.connect(self.db)) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM records").fetchone()[0], 4)
            self.assertEqual(db.execute("SELECT count(*) FROM record_counts").fetchone()[0], 4)
        self.assertEqual([x[0] for x in self.sent], ["population","add","add","add"])

    def test_no_baseline_sick_and_dead_together(self):
        self.post("records", self.entry(sick=2, dead=1))
        self.assertEqual(self.numbers(), (0,2,1,3,2))
        self.post("records", self.entry(dead=1,dead_sick=1,recovered=1))
        self.assertEqual(self.numbers(), (1,0,2,3,2))
        self.post("records", self.entry(coop="B", healthy=5, sick=3, dead=2))
        self.assertEqual(self.numbers(coop="B"), (0,3,2,5,3))
        self.assertEqual(self.numbers(), (1,3,4,8,5))
        self.post("records", self.entry(coop="B", sick=1), 400)
        self.post("records", self.entry(coop="B", dead=4, dead_sick=4), 400)
        self.assertEqual(len(self.sent), 3)

    def test_legacy_to_groups_and_mixed_xls(self):
        self.post("population", dict(coop="01", date="2023-12-12", count=10, prefix="A"))
        self.post("records", dict(coop="01", date="2023-12-20", bird="A-0002", status="sick"))
        self.post("records", dict(coop="02", date="2024-02-01", bird="A-0001", status="healthy"))
        self.post("records", self.entry(sick=2, dead=1, dead_sick=1))
        self.assertEqual(self.numbers("2024-01"), (9,1,0,10,0))
        self.assertEqual(self.numbers(coop="01"), (6,2,1,9,2))
        self.assertEqual(self.numbers(coop="02"), (1,0,0,1,0))
        data = self.client.get("/api/monthly.xls").data
        book = xlrd.open_workbook(file_contents=data)
        self.assertEqual(book.sheet_names(), ["Ringkasan", "Status ayam", "Riwayat"])
        rows = book.sheet_by_name("Riwayat")
        self.assertNotIn("Kode ayam", rows.row_values(3))
        self.assertEqual(rows.row_values(4)[1:7], ["01", 0, 2, 1, 1, 0])
        self.assertIn("Status lama", rows.cell_value(5,9))

    def test_stale_edits_deletes_and_later_dependencies(self):
        self.post("records", self.entry("2024-01-01", healthy=7))
        self.post("records", self.entry("2024-01-23", sick=5))
        self.post("records", self.entry(recovered=4))
        illness, initial = self.month("2024-01")["history"]
        path = "/api/records/" + str(illness["id"])
        self.assertEqual(self.client.put(path, json=dict(self.entry("2024-01-23",sick=3),
                                                        previous=illness)).status_code,400)
        self.assertEqual(self.client.delete(path, json=dict(previous=illness)).status_code,400)
        self.assertEqual(self.client.delete("/api/records/1", json=dict(previous=initial)).status_code,400)
        self.assertEqual(len(self.sent),3)
        self.assertEqual(self.client.put(path, json=dict(self.entry("2024-01-23",sick=4),
                                                        previous=illness)).status_code,200)
        self.assertEqual(self.numbers(), (7,0,0,7,0))
        self.assertEqual(self.client.delete(path, json=dict(previous=illness)).status_code,409)
        self.assertEqual(self.client.delete("/api/records/3",
                                           json=dict(previous=self.month()["history"][0])).status_code,200)
        self.assertEqual(self.numbers(), (3,4,0,7,0))
        self.assertEqual([x[0] for x in self.sent[-2:]], ["edit", "delete"])

    def test_strict_amounts_and_duplicate_reports(self):
        for counts in [None, [], {}, {"bad":1}, {"dead_sick":2, "dead":1},
                       *({"sick": v} for v in [0, 1_000_001, -1, True, 0.23, "1", None])]:
            with self.subTest(counts=counts):
                self.post("records",dict(self.entry(),counts=counts),400)
        self.post("records",dict(self.entry(sick=1),bird="A",status="healthy"),400)
        self.assertFalse(self.sent)
        admin = self.user
        self.user = dict(id=42, name="Petugas", role="user")
        report = dict(self.entry(sick=2,dead=1), case_id="DA-01020304", note="=1+1")
        self.post("records", report, 403)
        self.post("reports", dict(report,reporter="Palsu"), 400)
        self.post("reports", dict(report,photo="not-jpeg"), 400)
        self.assertFalse(self.sent)
        self.post("reports",report)
        self.post("reports",report,409)
        self.assertEqual([event[0] for event in self.sent], ["report"])
        row = self.month()["history"][0]
        self.assertNotIn("bird",row)
        self.assertNotIn("status",row)
        self.assertEqual(row["reporter"], "Petugas")
        self.user = admin
        self.assertEqual(self.client.put("/api/records/1",json=dict(report,previous=row)).status_code,200)
        sheet = xlrd.open_workbook(file_contents=self.client.get("/api/monthly.xls").data).sheet_by_name("Riwayat")
        self.assertEqual(sheet.row_values(4)[9:], ["=1+1", "Petugas", "Pengelola"])


if __name__ == "__main__":
    unittest.main()
