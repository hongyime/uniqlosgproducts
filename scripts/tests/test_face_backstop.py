"""Offline unit tests for face_backstop: fake detector injected, no cv2/network.

Run: python -m unittest discover -s scripts/tests
"""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import face_backstop as fb


class FakeDetector:
    """Returns a preset number of boxes per path; records every call."""

    def __init__(self, counts):
        self.counts = counts
        self.calls = []

    def __call__(self, path):
        self.calls.append(str(path))
        return [(0, 0, 10, 10)] * self.counts.get(str(path), 0)


def rec(i, path, category="women"):
    return {"id": f"E{i}", "category": category, "path": path}


class ImportTests(unittest.TestCase):
    def test_module_import_does_not_load_cv2(self):
        # face_backstop is imported at module load above; if it imported cv2 at
        # top level this would already have failed on a machine without opencv.
        self.assertNotIn("cv2", sys.modules)


class CountingTests(unittest.TestCase):
    def test_detector_called_once_per_record(self):
        det = FakeDetector({"a.jpg": 1, "b.jpg": 0})
        fb.FaceBackstop(det).evaluate([rec(1, "a.jpg"), rec(2, "b.jpg")])
        self.assertEqual(det.calls, ["a.jpg", "b.jpg"])

    def test_faces_counted_per_image_and_total(self):
        det = FakeDetector({"a.jpg": 3, "b.jpg": 2})
        result = fb.FaceBackstop(det).evaluate([rec(1, "a.jpg"), rec(2, "b.jpg")])
        self.assertEqual([v["faces"] for v in result["verdicts"]], [3, 2])
        self.assertEqual(result["summary"]["faces_detected"], 5)


class ThresholdTests(unittest.TestCase):
    def test_min_faces_threshold_controls_flagging(self):
        det = FakeDetector({"a.jpg": 2, "b.jpg": 1})
        flagged = fb.FaceBackstop(det, min_faces=2).evaluate(
            [rec(1, "a.jpg"), rec(2, "b.jpg")]
        )["summary"]["flagged"]
        self.assertEqual(flagged, 1)  # only a.jpg has >= 2 boxes

    def test_has_face_respects_threshold(self):
        det = FakeDetector({"a.jpg": 1})
        self.assertTrue(fb.FaceBackstop(det, min_faces=1).has_face("a.jpg"))
        self.assertFalse(fb.FaceBackstop(det, min_faces=2).has_face("a.jpg"))


class SummaryMathTests(unittest.TestCase):
    def test_false_keep_rate_and_category_breakdown(self):
        det = FakeDetector({"a.jpg": 1, "b.jpg": 0, "c.jpg": 1, "d.jpg": 0})
        records = [rec(1, "a.jpg"), rec(2, "b.jpg"),
                   rec(3, "c.jpg", "men"), rec(4, "d.jpg", "men")]
        s = fb.FaceBackstop(det).evaluate(records)["summary"]
        self.assertEqual(s["sampled"], 4)
        self.assertEqual(s["downloaded_ok"], 4)
        self.assertEqual(s["errors"], 0)
        self.assertEqual(s["flagged"], 2)
        self.assertAlmostEqual(s["false_keep_rate"], 0.5)
        self.assertEqual(s["by_category"]["women"]["flagged"], 1)
        self.assertEqual(s["by_category"]["men"]["flagged"], 1)

    def test_detector_error_is_counted_not_fatal(self):
        def boom(_path):
            raise ValueError("bad image")

        s = fb.FaceBackstop(boom).evaluate([rec(1, "x.jpg")])["summary"]
        self.assertEqual(s["errors"], 1)
        self.assertEqual(s["downloaded_ok"], 0)
        self.assertEqual(s["flagged"], 0)
        self.assertEqual(s["false_keep_rate"], 0.0)

    def test_empty_sample_has_zero_rate(self):
        s = fb.FaceBackstop(FakeDetector({})).evaluate([])["summary"]
        self.assertEqual(s["sampled"], 0)
        self.assertEqual(s["false_keep_rate"], 0.0)


class InputParsingTests(unittest.TestCase):
    def test_latest_loader_skips_products_without_photo(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "latest.json"
            path.write_text('{"products": ['
                            '{"productId":"E1","priceGroup":"00","category":"women","photo":"u1"},'
                            '{"productId":"E2","priceGroup":"00","category":"men"}]}',
                            encoding="utf-8")
            records = fb.load_records_from_latest(path)
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0], {"id": "E1-00", "category": "women", "url": "u1"})

    def test_urls_loader_reads_lines_and_json_array(self):
        with tempfile.TemporaryDirectory() as tmp:
            lines = Path(tmp) / "urls.txt"
            lines.write_text("# comment\nhttps://x/a.jpg\n\nhttps://x/b.jpg\n", encoding="utf-8")
            arr = Path(tmp) / "urls.json"
            arr.write_text('["https://x/a.jpg"]', encoding="utf-8")
            self.assertEqual(len(fb.load_records_from_urls(lines)), 2)
            self.assertEqual(len(fb.load_records_from_urls(arr)), 1)


if __name__ == "__main__":
    unittest.main()
