"""Unit tests for scrape_uniqlo helpers: packshot rule, dedupe, pagination,
retry behaviour, and checkpoint resume. Stdlib unittest only (mirrors
smucourses pipeline tests); run: python -m unittest discover -s scripts/tests
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import scrape_uniqlo as sq


class FakeResponse:
    def __init__(self, payload, error=None, headers=None):
        self._payload = payload
        self._error = error
        self.headers = headers or {}

    def raise_for_status(self):
        if self._error:
            raise self._error

    def json(self):
        return self._payload


class PagedSession:
    """Fake session serving listing pages keyed by the offset query param."""

    def __init__(self, pages):
        self.pages = pages  # offset -> FakeResponse

    def get(self, url, headers=None, timeout=None):
        offset = int(url.split("offset=")[1].split("&")[0])
        return self.pages[offset]


def listing_page(items, total):
    return FakeResponse({"status": "ok", "result": {"items": items, "pagination": {"total": total}}})


class HeaderTests(unittest.TestCase):
    def test_only_client_id_header_is_manual(self):
        # curl_cffi impersonation owns UA/Accept/ordering; a manual UA desyncs
        # from the TLS fingerprint and Akamai scores the mismatch.
        self.assertEqual(sq.HEADERS, {"x-fr-clientid": "uq.sg.web-spa"})


class PackshotTests(unittest.TestCase):
    def test_prefers_main_entry_without_model(self):
        item = {"images": {"main": {"09": {"image": "model.jpg", "model": [{}]},
                                     "10": {"image": "pack.jpg"}},
                           "sub": [{"image": "sub.jpg"}]}}
        self.assertEqual(sq.packshot(item), "pack.jpg")

    def test_falls_back_to_sub_without_model(self):
        item = {"images": {"main": {"09": {"image": "model.jpg", "model": [{}]}},
                           "sub": [{"image": "sub-model.jpg", "model": [{}]},
                                   {"image": "sub-pack.jpg"}]}}
        self.assertEqual(sq.packshot(item), "sub-pack.jpg")

    def test_none_when_every_entry_has_model(self):
        item = {"images": {"main": {"09": {"image": "m.jpg", "model": [{}]}}, "sub": []}}
        self.assertIsNone(sq.packshot(item))

    def test_none_when_no_images(self):
        self.assertIsNone(sq.packshot({}))

    def test_chip_fallback_when_only_on_model_shots(self):
        # Measured 2026-12-13: 9 listings have only model[] main/sub shots but
        # do have garment-only chip swatches; chip is the human-free fallback.
        item = {"images": {"main": {"09": {"image": "m.jpg", "model": [{}]}},
                           "sub": [{"image": "s.jpg", "model": [{}]}],
                           "chip": {"09": "https://x/chip.jpg"}}}
        self.assertEqual(sq.packshot(item), "https://x/chip.jpg")


class VariantColourTests(unittest.TestCase):
    def test_fetch_variants_merges_listing_colour_names(self):
        payload = {"status": "ok", "result": {
            "l2s": [{"l2Id": "L1", "color": {"code": "COL22", "displayCode": "22"},
                     "size": {"displayCode": "110"}}],
            "stocks": {"L1": {"statusCode": "IN_STOCK", "quantity": 9}},
            "prices": {"L1": {"guest": {"base": {"value": 19.9}}}},
        }}

        class OneShot:
            def get(self, url, headers=None, timeout=None):
                return FakeResponse(payload)

        with patch.object(sq.time, "sleep", lambda *_: None):
            variants = sq.fetch_variants(OneShot(), "E1", "00", {"22": "ORANGE"})
        self.assertEqual(variants[0]["color"], "22")
        self.assertEqual(variants[0]["colorName"], "ORANGE")


class StoreStockTests(unittest.TestCase):
    def test_merges_keywords_dedupes_and_sorts_by_store_name(self):
        by_keyword = {
            "ION Orchard": [{"storeId": "101518", "storeName": "ION Orchard", "stockStatus": "LOW_STOCK"}],
            "Bugis+": [{"storeId": "106863", "storeName": "Bugis+", "stockStatus": "IN_STOCK"},
                       {"storeId": "101518", "storeName": "ION Orchard", "stockStatus": "LOW_STOCK"}],
        }

        class KeywordSession:
            def get(self, url, headers=None, timeout=None):
                import urllib.parse as up
                kw = up.unquote_plus(url.split("keyword=")[1].split("&")[0])
                return FakeResponse({"status": "ok", "result": {"stores": by_keyword.get(kw, [])}})

        with patch.object(sq.time, "sleep", lambda *_: None):
            got = sq.fetch_store_stock(KeywordSession(), "L1", "00", ("ION Orchard", "Bugis+"))
        self.assertEqual([s["storeName"] for s in got], ["Bugis+", "ION Orchard"])
        self.assertEqual(got[1]["stockStatus"], "LOW_STOCK")

    def test_no_keywords_makes_no_calls(self):
        class Exploding:
            def get(self, url, headers=None, timeout=None):
                raise AssertionError("must not be called")

        self.assertEqual(sq.fetch_store_stock(Exploding(), "L1", "00", ()), [])


class DedupeTests(unittest.TestCase):
    def test_drops_repeat_product_and_price_group(self):
        items = [
            {"productId": "E1", "priceGroup": "00"},
            {"productId": "E1", "priceGroup": "00"},
            {"productId": "E1", "priceGroup": "01"},
            {"productId": "E2", "priceGroup": "00"},
        ]
        self.assertEqual(len(sq.dedupe_listing(items)), 3)


class PaginationTests(unittest.TestCase):
    def test_walks_offsets_until_total_covered(self):
        page1 = [{"productId": f"E{i}", "priceGroup": "00"} for i in range(100)]
        page2 = [{"productId": "E100", "priceGroup": "00"}]
        session = PagedSession({0: listing_page(page1, 101), 100: listing_page(page2, 101)})
        with patch.object(sq.time, "sleep", lambda *_: None):
            items, total = sq.fetch_listing(session, 5855, None)
        self.assertEqual((len(items), total), (101, 101))

    def test_max_products_trims_and_stops(self):
        page1 = [{"productId": f"E{i}", "priceGroup": "00"} for i in range(100)]
        session = PagedSession({0: listing_page(page1, 500)})
        with patch.object(sq.time, "sleep", lambda *_: None):
            items, total = sq.fetch_listing(session, 5855, 5)
        self.assertEqual((len(items), total), (5, 500))


class RetryTests(unittest.TestCase):
    def test_retries_status_nok_then_succeeds(self):
        calls = {"n": 0}

        class Flaky:
            def get(self, url, headers=None, timeout=None):
                calls["n"] += 1
                if calls["n"] < 3:
                    return FakeResponse({"status": "nok", "error": {"code": "x"}})
                return FakeResponse({"status": "ok", "result": {"v": 1}})

        with patch.object(sq.time, "sleep", lambda *_: None):
            self.assertEqual(sq.get_result(Flaky(), "http://x"), {"v": 1})
        self.assertEqual(calls["n"], 3)

    def test_raises_loudly_after_attempts_exhausted(self):
        class Dead:
            def get(self, url, headers=None, timeout=None):
                raise RuntimeError("403")

        with patch.object(sq.time, "sleep", lambda *_: None):
            with self.assertRaises(RuntimeError):
                sq.get_result(Dead(), "http://x")


class CheckpointTests(unittest.TestCase):
    def test_roundtrip_and_corrupt_tail_tolerated(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "checkpoint.jsonl"
            sq.append_checkpoint(path, {"category": "women", "productId": "E1", "priceGroup": "00", "name": "a"})
            sq.append_checkpoint(path, {"category": "men", "productId": "E1", "priceGroup": "00", "name": "b"})
            with path.open("a", encoding="utf-8") as fh:  # simulate crash mid-append
                fh.write('{"productId": "E3", "price')
            done = sq.load_checkpoint(path)
            # Same (productId, priceGroup) in two departments both survive resume.
            self.assertEqual(sorted(done), [("men", "E1", "00"), ("women", "E1", "00")])

    def test_missing_checkpoint_is_empty(self):
        self.assertEqual(sq.load_checkpoint(Path("/nonexistent/ckpt.jsonl")), {})

    def test_atomic_write_leaves_no_tmp(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "latest.json"
            sq.atomic_write_json(path, {"a": 1}, indent=1)
            self.assertEqual(json.loads(path.read_text()), {"a": 1})
            self.assertFalse(Path(str(path) + ".tmp").exists())


if __name__ == "__main__":
    unittest.main()
