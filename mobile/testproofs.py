from base64 import b64encode
from contextlib import contextmanager
from io import BytesIO
from pathlib import Path
import sqlite3
import sys
import unittest
from unittest.mock import patch

from flask import Flask, g
from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = next(path for path in (HERE / "desktop", HERE, HERE.parent) if (path / "proofs.py").is_file())
sys.path.insert(0, str(ROOT))
from proofs import MAX_BYTES, install_proofs, proof_usage, save_proof, visible_proofs


def jpeg(width=240, height=180, progressive=False):
    out = BytesIO()
    Image.new("RGB", (width, height), "#347a6b").save(out, format="JPEG", progressive=progressive)
    return out.getvalue()


def encoded(data):
    return b64encode(data).decode("ascii")


class ProofTests(unittest.TestCase):
    admin = dict(id=5, role="admin")
    owner = dict(id=12, role="user")
    staff = dict(id=19, role="user")
    photo = "/api/reports/1/photo"
    remove = "/api/admin/reports/1/remove-photo"

    def setUp(self):
        db = self.db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.execute("CREATE TABLE records(id INTEGER PRIMARY KEY, reporter_id INTEGER)")
        db.executemany("INSERT INTO records VALUES(?,?)", [(1,12), (2,19), (3,None)])
        db.commit()
        self.user = self.owner
        self.raw = jpeg()
        self.blob = encoded(self.raw)
        self.app = Flask(__name__)
        self.app.config.update(TESTING=True)
        self.enterContext(self.app.app_context())

        @contextmanager
        def database(write=False):
            with db:
                yield db

        @self.app.before_request
        def identity():
            g.user = self.user

        with patch("flock.database", database):
            install_proofs(self.app)
        self.client = self.app.test_client()

    def test_old_database_missing_table_and_new_record_transaction(self):
        self.assertEqual(proof_usage(self.db), dict(used=0, limit=20 * 1024 * 1024))
        self.assertEqual(visible_proofs(self.db, self.owner, [1, 2]), [])
        self.assertEqual(self.client.get(self.photo).status_code, 404)
        self.user = self.admin
        self.assertEqual(self.client.post(self.remove, json={}).status_code, 404)
        with self.assertRaises(ValueError), self.db:
            self.db.execute("INSERT INTO records VALUES (4,12)")
            save_proof(self.db, 4, self.blob)
            raise ValueError("Roll back report")
        self.assertEqual(proof_usage(self.db)["used"], 0)
        self.assertIsNone(self.db.execute("SELECT id FROM records WHERE id=4").fetchone())

    def test_jpeg_structure_size_and_dimensions(self):
        self.assertTrue(save_proof(self.db, 1, encoded(jpeg(480,480,True))))
        self.assertTrue(save_proof(self.db, 2, self.blob))
        original = proof_usage(self.db)
        oversized = self.raw[:2] + b"\xff\xfe" + (MAX_BYTES+2).to_bytes(2,"big") + bytes(MAX_BYTES) + self.raw[2:]
        for bad in [None, "", "not a JPEG", "data:image/jpeg;base64,"+self.blob,
                    encoded(b"\x89PNG\r\n"), encoded(b"\xff\xd8\xff\xd9"),
                    encoded(self.raw[:20]+b"\xff\xd9"), encoded(self.raw+b"trailer"),
                    encoded(self.raw[:-2]), encoded(jpeg(481,10)), encoded(jpeg(10,481)), encoded(oversized)]:
            with self.assertRaises(ValueError):
                save_proof(self.db, 1, bad)
        self.assertEqual(proof_usage(self.db), original)
        with self.assertRaises(ValueError):
            save_proof(self.db, 99, self.blob)

    def test_quota_and_delete_preserve_flock_record(self):
        self.app.config["PROOF_QUOTA_BYTES"] = len(self.raw)
        self.assertTrue(save_proof(self.db, 1, self.blob))
        self.assertTrue(save_proof(self.db, 1, self.blob))
        self.assertFalse(save_proof(self.db, 2, self.blob))
        self.assertEqual(proof_usage(self.db), dict(used=len(self.raw),limit=len(self.raw)))
        self.user = self.admin
        self.assertEqual(self.client.post(self.remove).status_code, 400)
        self.assertEqual(self.client.post(self.remove,json={"id":2}).status_code, 400)
        self.assertEqual(self.client.post(self.remove,json={}).json["usage"]["used"], 0)
        self.assertEqual(self.client.get(self.photo).status_code, 404)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM records").fetchone()[0], 3)
        self.assertTrue(save_proof(self.db, 2, self.blob))

    def test_visibility_and_route_authorization(self):
        for i in range(1,4):
            self.assertTrue(save_proof(self.db, i, self.blob))
        ids = [2,3,1,1,*range(4,1200)]
        self.assertEqual(visible_proofs(self.db, self.admin, ids), [2,3,1])
        self.assertEqual(visible_proofs(self.db, self.owner, ids), [1])
        self.assertEqual(visible_proofs(self.db, self.staff, ids), [2])
        self.assertEqual(visible_proofs(self.db, None, ids), [])
        self.assertEqual(self.client.get(self.photo).json, {"photo":self.blob})
        self.assertIn("no-store", self.client.get(self.photo).headers["Cache-Control"])
        self.assertEqual(self.client.post(self.remove, json={}).status_code, 403)
        self.user = self.staff
        self.assertEqual(self.client.get(self.photo).status_code, 403)
        self.assertEqual(self.client.post(self.remove, json={}).status_code, 403)
        self.user = None
        self.assertEqual(self.client.get(self.photo).status_code, 401)
        self.assertEqual(self.client.post(self.remove, json={}).status_code, 401)
        self.user = self.admin
        self.assertEqual(self.client.get(self.photo).json["photo"], self.blob)
        self.assertEqual(self.client.get("/api/reports/3/photo").status_code, 200)


if __name__ == "__main__":
    unittest.main()
