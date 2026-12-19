from io import BytesIO
import unittest
from unittest.mock import patch

from PIL import Image

import app
from evidence import PAPERS, SIGNS, lookup


def photo(color="white", size=256, pattern=False):
    image = Image.new("RGB", (size, size), color)
    if pattern:
        for x in range(0, size, 16):
            image.paste("black", (x, 0, x + 8, size))
    stream = BytesIO()
    image.save(stream, "PNG")
    stream.seek(0)
    return stream, "uji.png"


class ScreeningTests(unittest.TestCase):
    def setUp(self):
        self.client = app.app.test_client()
        self.installed = self.enterContext(patch.object(app.language, "installed", return_value=False))
        self.choose = self.enterContext(patch.object(app.language, "choose", return_value=0))

    def screen(self, answers, token=None):
        response = self.client.post("/api/skrining", json={"answers": answers, "token": token})
        self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
        return response.get_json()

    def test_shared_sign_preserves_both_citations(self):
        report = self.screen({"fluid": "yes"})
        self.assertEqual({row["code"] for row in report["results"]}, {"KOR", "IB"})
        for row in report["results"]:
            self.assertEqual(row["matches"], ["fluid"])
            paper = PAPERS[row["code"]]
            self.assertTrue(any(text in row["text"] for keys, text in paper["passages"] if "fluid" in keys))
        self.assertIsNone(report["llm"])
        self.choose.assert_not_called()

    def test_catalog_has_traceable_passages_for_every_anchor(self):
        for code, paper in PAPERS.items():
            with self.subTest(code=code):
                self.assertTrue(paper["url"].startswith("https://"))
                self.assertTrue(paper["doi"].startswith("10."))
                self.assertTrue(paper["location"])
                for key in paper["anchors"]:
                    self.assertIn(key, SIGNS)
                    row = next(r for r in lookup({key}) if r["code"] == code)
                    self.assertEqual(row["matches"], [key])
                    self.assertTrue(row["options"])

    def test_every_candidate_passage_supports_every_listed_match(self):
        for mask in range(1 << len(SIGNS)):
            positive = {key for i, key in enumerate(SIGNS) if mask & (1 << i)}
            for row in lookup(positive):
                self.assertTrue(row["options"])
                evidence = PAPERS[row["code"]]["passages"]
                for option in row["options"]:
                    self.assertTrue(any(set(row["matches"]).issubset(keys) and option == body
                                        for keys, body in evidence))

    def test_note_suggestions_are_separate_and_require_confirmation(self):
        response = self.client.post("/api/saran", json={"note": "Tidak batuk, tapi sering bersin dan matanya berair."})
        self.assertEqual(set(response.get_json()["keys"]), {"cough", "fluid"})
        response = self.client.post("/api/saran", json={"note": "Ayam tidak batuk dan tidak mau makan."})
        self.assertEqual(response.get_json()["keys"], ["appetite"])
        self.assertEqual(self.client.post("/api/saran", json={"note": 3}).status_code, 400)
        self.assertEqual(self.client.post("/api/skrining", json={"note": "batuk"}).status_code, 400)

    def test_each_paragraph_mentions_the_correct_input(self):
        report = self.screen({"nodule": "yes"}, app.signer.dumps(["scab"]))
        text = report["results"][0]["text"]
        self.assertIn("Foto menunjukkan pola yang menyerupai keropeng", text)
        self.assertIn("Pengamat mencatat bintil", text)

    def test_no_disease_from_nonspecific_or_missing_signs(self):
        report = self.screen({"appetite": "yes", "lethargy": "yes", "neck": "?"})
        self.assertEqual(report["results"], [])
        self.assertEqual(report["urgency"], "review")
        negative = self.screen({"fluid": "no", "scab": "?"})
        self.assertEqual(negative["results"], [])
        self.assertEqual(negative["urgency"], "unknown")

    def test_signed_image_deduplicates_and_distinguishes_unknown_from_no(self):
        with patch.object(app, "predict", return_value=[{"key": "scab"}] * 2) as predict:
            result = self.client.post("/deteksi", data={"foto": photo(pattern=True)})
        self.assertEqual(result.status_code, 200)
        predict.assert_called_once()
        token = result.get_json()["token"]
        report = self.screen({"scab": "?", "nodule": "yes"}, token)
        self.assertEqual(report["positive"], ["nodule", "scab"])
        self.assertEqual(report["results"][0]["code"], "POX")
        self.assertEqual(len(report["results"][0]["matches"]), 2)
        denied = self.screen({"scab": "no"}, token)
        self.assertEqual(denied["conflicts"], ["scab"])
        self.assertEqual(denied["positive"], [])
        self.assertEqual(denied["results"], [])
        self.assertEqual(denied["urgency"], "review")

    def test_urgent_signs_including_disputed_photo(self):
        for key in ("neck", "breath", "paralysis"):
            with self.subTest(key=key):
                self.assertEqual(self.screen({key: "yes"})["urgency"], "urgent")
        report = self.screen({"neck": "no"}, app.signer.dumps(["neck"]))
        self.assertEqual(report["urgency"], "urgent")
        self.assertEqual(report["results"], [])

    def test_rejects_bad_payloads_and_tampered_token(self):
        for data in ([], {}, {"answers": []}, {"answers": {"face": "?"}},
                     {"answers": {"fake": "yes"}}, {"answers": {"fluid": True}},
                     {"token": 12}, {"token": "X" + app.signer.dumps(["scab"])}):
            with self.subTest(data=data):
                response = self.client.post("/api/skrining", json=data)
                self.assertEqual(response.status_code, 400)
                self.assertIn("error", response.get_json())

    @patch.object(app, "predict")
    def test_bad_photos_never_reach_detector(self, predict):
        for payload, status in (({}, 400), ({"foto": (BytesIO(b"invalid"), "x.png")}, 400),
                                ({"foto": photo(size=64)}, 422), ({"foto": photo("black")}, 422),
                                ({"foto": photo("gray")}, 422)):
            response = self.client.post("/deteksi", data=payload)
            self.assertEqual(response.status_code, status)
            self.assertNotIn("token", response.get_json())
        predict.assert_not_called()

    def test_llm_cannot_change_eligible_papers_and_failure_falls_back(self):
        answers = {"fluid": "yes", "cough": "yes"}
        baseline = self.screen(answers)
        self.assertEqual([row["code"] for row in baseline["results"]], ["IB", "KOR"])
        self.installed.return_value = True
        self.choose.side_effect = lambda task, context, options: len(options) - 1
        selected = self.screen(answers)
        self.assertTrue(selected["llm"])
        for row, original in zip(selected["results"], baseline["results"], strict=True):
            self.assertEqual(row["code"], original["code"])
            self.assertEqual(row["matches"], original["matches"])
            self.assertTrue(any(body in row["text"] for _, body in PAPERS[row["code"]]["passages"]))
        self.choose.side_effect = RuntimeError("model gagal dimuat")
        with self.assertLogs(app.app.logger, level="ERROR"):
            fallback = self.screen(answers)
        self.assertIsNone(fallback["llm"])
        self.assertEqual(fallback["results"], baseline["results"])


if __name__ == "__main__":
    unittest.main()
