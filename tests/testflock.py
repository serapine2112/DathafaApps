from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from app import app

try:
    import xlrd
except ImportError:
    xlrd = None


class FlockTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(TemporaryDirectory())
        db = str(Path(directory) / "test.sqlite3")
        self.enterContext(patch.dict(app.config, FLOCK_DB=db, TESTING=True))
        self.client = app.test_client()

    @staticmethod
    def entry(bird="A-001", status="healthy", day="2024-01-10", coop="01", note=""):
        return dict(bird=bird, status=status, date=day, coop=coop, note=note, case_id="")

    def add(self, *args, **kwargs):
        response = self.client.post("/api/records", json=self.entry(*args, **kwargs))
        self.assertEqual(response.status_code, 201, response.get_data(as_text=True))
        return response.get_json()["id"]

    def monthly(self, month="2024-01", coop=""):
        response = self.client.get("/api/monthly", query_string={"month": month, "coop": coop})
        self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
        data = response.get_json()
        totals = data["totals"]
        self.assertEqual(totals["total"], sum(totals[k] for k in ("healthy", "sick", "dead")))
        self.assertEqual(totals["total"], len(data["birds"]))
        self.assertEqual(len({r["bird"] for r in data["birds"]}), len(data["birds"]))
        return data

    def test_latest_status_per_bird_and_distinct_sick_during_month(self):
        self.add()
        self.add("A-001", "sick", "2024-01-11")
        self.add("A-001", "sick", "2024-01-12")
        self.add("A-001", "healthy", "2024-01-12")
        self.add("A-002", "sick")
        self.add("A-003", "sick")
        self.add("A-003", "dead", "2024-01-23")
        data = self.monthly()
        totals = data["totals"]
        self.assertEqual([totals[k] for k in ("healthy", "sick", "dead", "ever_sick")],
                         [1, 1, 1, 3])
        self.assertEqual(len(data["history"]), 7)
        latest = {r["bird"]: r["status"] for r in data["birds"]}
        self.assertEqual(latest, {"A-001": "healthy", "A-002": "sick", "A-003": "dead"})

    def test_population_is_atomic_and_reuses_codes_for_changes(self):
        population = dict(date="2024-01-02", coop="01", prefix="K01", count=5)
        response = self.client.post("/api/population", json=population)
        self.assertEqual(response.get_json(), dict(count=5, first="K01-0001", last="K01-0005"))
        self.add("k01-0002", "dead")
        self.add("K01-0004", "sick")
        self.assertEqual(self.monthly()["totals"], dict(healthy=3, sick=1, dead=1, total=5, ever_sick=1))
        self.assertEqual(self.monthly("2024-02")["totals"]["total"], 4)
        self.assertEqual(self.client.post("/api/population", json=population).status_code, 400)
        self.add("NEXT-0004")
        response = self.client.post("/api/population", json=dict(population, prefix="NEXT"))
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.monthly()["totals"]["total"], 6)

    def test_duplicate_screening_and_empty_xls(self):
        self.assertEqual(self.client.get("/api/monthly.xls?month=2024-01").status_code, 200)
        row = dict(self.entry(), case_id="DA-AABB1122")
        self.assertEqual(self.client.post("/api/records", json=row).status_code, 201)
        self.assertEqual(self.client.post("/api/records", json=row).status_code, 409)
        self.assertEqual(len(self.monthly()["history"]), 1)

    def test_rollover_counts_death_only_once_and_excludes_future_changes(self):
        self.add("A-001", "healthy", "2024-01-31")
        self.add("A-002", "sick", "2024-01-31")
        self.add("A-003", "dead", "2024-01-31")
        self.add("A-001", "dead", "2024-02-29")
        self.add("A-002", "healthy", "2024-03-01")
        self.assertEqual(self.monthly()["totals"]["total"], 3)
        feb = self.monthly("2024-02")
        self.assertEqual(len(feb["history"]), 1)
        self.assertEqual(feb["totals"]["ever_sick"], 0)
        self.assertEqual({r["bird"]: (r["status"], r["carried"]) for r in feb["birds"]},
                         {"A-001": ("dead", False), "A-002": ("sick", True)})
        march = self.monthly("2024-03")
        self.assertEqual(march["totals"]["dead"], 0)
        self.assertEqual(march["totals"]["healthy"], 1)
        self.assertEqual(self.monthly("2024-04")["history"], [])

    def test_move_is_counted_in_latest_coop_but_history_stays_at_event_location(self):
        self.add("A-001", "sick", "2024-01-02", "01")
        self.add("A-001", "healthy", "2024-01-20", "02")
        self.add("A-002", "healthy", "2024-01-08", "01")
        data = self.monthly()
        self.assertEqual({row["coop"]: row["total"] for row in data["by_coop"]},
                         {"01": 1, "02": 1})
        old = self.monthly(coop="01")
        self.assertEqual([r["bird"] for r in old["birds"]], ["A-002"])
        self.assertEqual({r["coop"] for r in old["history"]}, {"01"})
        self.assertEqual(old["totals"]["ever_sick"], 1)
        self.assertEqual([r["bird"] for r in self.monthly(coop="02")["birds"]], ["A-001"])

    def test_backdated_entry_does_not_supersede_newer_date(self):
        self.add("A-001", "healthy", "2024-01-20")
        self.add("A-001", "sick", "2024-01-02")
        self.assertEqual(self.monthly()["totals"]["healthy"], 1)
        response = self.client.post("/api/records", json=self.entry(status="dead", day="2024-01-10"))
        self.assertTrue(400 <= response.status_code < 500)
        self.assertEqual(len(self.monthly()["history"]), 2)

    def test_death_blocks_followups_until_original_record_is_corrected(self):
        record = self.add(status="dead")
        next_day = self.entry(day="2024-01-11")
        rejected = self.client.post("/api/records", json=next_day)
        self.assertTrue(400 <= rejected.status_code < 500)
        corrected = self.client.put(f"/api/records/{record}", json=self.entry(status="sick"))
        self.assertEqual(corrected.status_code, 200, corrected.get_data(as_text=True))
        self.assertEqual(self.monthly()["totals"]["dead"], 0)
        self.add(day="2024-01-11")
        self.assertEqual(len(self.monthly()["history"]), 2)
        rejected = self.client.put(f"/api/records/{record}", json=self.entry(status="dead"))
        self.assertTrue(400 <= rejected.status_code < 500)
        self.assertEqual(self.monthly()["totals"]["ever_sick"], 1)

    def test_invalid_input_leaves_no_records(self):
        tomorrow = (date.today() + timedelta(days=2)).isoformat()
        for change in ({"date": "2024-02-30"}, {"date": tomorrow}, {"status": "unknown"},
                       {"status": None}, {"bird": "   "}, {"coop": ""}):
            with self.subTest(change=change):
                response = self.client.post("/api/records", json={**self.entry(), **change})
                self.assertTrue(400 <= response.status_code < 500)
        self.assertEqual(self.monthly()["history"], [])
        for path in ("/api/monthly", "/api/monthly.xls"):
            response = self.client.get(path, query_string={"month": "2024-13"})
            self.assertTrue(400 <= response.status_code < 500)

    def test_excel_is_a_filtered_binary_workbook(self):
        self.add("A-001", "sick", note="=1+1")
        self.add("B-002", "healthy", coop="02")
        response = self.client.get("/api/monthly.xls", query_string={"month": "2024-01", "coop": "01"})
        self.assertEqual(response.status_code, 200)
        self.assertIn(".xls", response.headers["Content-Disposition"])
        self.assertTrue(response.data.startswith(bytes.fromhex("D0CF11E0A1B11AE1")))
        if xlrd is not None:
            book = xlrd.open_workbook(file_contents=response.data)
            self.assertEqual(book.sheet_names()[:3], ["Ringkasan", "Status ayam", "Riwayat"])
            cells = [cell.value for row in book.sheet_by_index(2).get_rows() for cell in row]
            self.assertIn("A-001", cells)
            self.assertNotIn("B-002", cells)
            self.assertIn("=1+1", cells)


if __name__ == "__main__":
    unittest.main()
