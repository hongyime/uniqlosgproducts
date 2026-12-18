"""Unit tests for eval_watchlist.evaluate(): price/back-in-stock/store alerts
with fake REST + Redis + store fetcher. No network.
Run: python -m unittest discover -s scripts/tests
"""
import sys
import tempfile
import unittest
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import eval_watchlist as ew

TODAY = "2026-12-14"


class FakeRest:
    def __init__(self, tables=None):
        self.tables = tables or {}

    def fetch(self, table, select):
        return list(self.tables.get(table, []))

    def upsert(self, table, rows, on_conflict, ignore_duplicates=False):
        keys = [c.strip() for c in on_conflict.split(",")]
        existing = self.tables.setdefault(table, [])
        index = {tuple(str(r.get(k)) for k in keys): i for i, r in enumerate(existing)}
        for row in rows:
            key = tuple(str(row.get(k)) for k in keys)
            if key in index:
                if ignore_duplicates:
                    continue
                existing[index[key]] = row
            else:
                index[key] = len(existing)
                existing.append(row)
        return len(rows)

    def delete_where(self, table, filt):  # unused by evaluate()
        raise AssertionError("evaluate must not delete")


class FakeRedis:
    def __init__(self, pre_acquired=()):
        self.acquired = set(pre_acquired)

    def try_acquire(self, key):
        if key in self.acquired:
            return False
        self.acquired.add(key)
        return True


def product(variants, category="kids", pid="E1", pg="00", name="Tee"):
    return {"category": category, "productId": pid, "priceGroup": pg, "name": name,
            "photo": "http://x/p.jpg", "variants": variants}


def variant(l2, price=19.9, promo=None, status="IN_STOCK"):
    return {"l2Id": l2, "color": "22", "colorName": "ORANGE", "size": "110",
            "price": price, "promo": promo, "statusCode": status, "quantity": 9}


def watch(**overrides):
    row = {"id": "w1", "user_id": "u1", "category": "kids", "product_id": "E1",
           "price_group": "00", "l2_id": None, "target_price": None, "store_alert": False}
    row.update(overrides)
    return row


class EvaluateTests(unittest.TestCase):
    def run_eval(self, rest, payload, history=None, redis=None, fetcher=None):
        return ew.evaluate(rest, payload, history or {}, redis=redis,
                           store_fetcher=fetcher, today=TODAY)

    def test_price_target_hit_and_miss(self):
        payload = {"products": [product([variant("L1", price=19.9)])]}
        hit = FakeRest({"watchlist": [watch(target_price=20.0)]})
        summary = self.run_eval(hit, payload)
        self.assertEqual(summary["alerts"], 1)
        self.assertEqual(hit.tables["alert_events"][0]["alert_type"], "price_target")

        miss = FakeRest({"watchlist": [watch(target_price=10.0)]})
        self.assertEqual(self.run_eval(miss, payload)["alerts"], 0)

    def test_variant_scoped_watch_ignores_other_variants(self):
        payload = {"products": [product([variant("L1", price=50.0), variant("L2", price=5.0)])]}
        rest = FakeRest({"watchlist": [watch(l2_id="L1", target_price=10.0)]})
        self.assertEqual(self.run_eval(rest, payload)["alerts"], 0)

    def test_back_in_stock_transition(self):
        payload = {"products": [product([variant("L1", status="IN_STOCK")])]}
        history = {("kids", "E1", "00", "L1"): "STOCK_OUT"}
        rest = FakeRest({"watchlist": [watch()]})
        self.run_eval(rest, payload, history)
        self.assertEqual(rest.tables["alert_events"][0]["alert_type"], "back_in_stock")

        rest2 = FakeRest({"watchlist": [watch()]})
        self.assertEqual(self.run_eval(rest2, payload, {})["alerts"], 0)

    def test_store_alert_first_sighting_then_quiet(self):
        payload = {"products": [product([variant("L1")])]}

        def fetcher(l2_id, price_group):
            return [{"storeId": "101518", "storeName": "ION Orchard", "stockStatus": "IN_STOCK"}]

        rest = FakeRest({"watchlist": [watch(store_alert=True)]})
        summary = self.run_eval(rest, payload, fetcher=fetcher)
        self.assertEqual(summary["alerts"], 1)
        self.assertEqual(summary["store_rows"], 1)
        self.assertEqual(rest.tables["alert_events"][0]["alert_type"], "store_stock")

        # Second run: previous snapshot already IN_STOCK -> no new alert,
        # but the snapshot row is refreshed.
        summary2 = self.run_eval(rest, payload, fetcher=fetcher)
        self.assertEqual(summary2["alerts"], 0)
        self.assertEqual(len(rest.tables["store_stock_snapshot"]), 1)

    def test_redis_dedupe_blocks_duplicate_alert(self):
        payload = {"products": [product([variant("L1", price=5.0)])]}
        rest = FakeRest({"watchlist": [watch(target_price=10.0)]})
        redis = FakeRedis(pre_acquired={f"alert:w1:price_target:{TODAY}"})
        self.assertEqual(self.run_eval(rest, payload, redis=redis)["alerts"], 0)

    def test_missing_product_skips_quietly(self):
        rest = FakeRest({"watchlist": [watch(product_id="NOPE", target_price=1.0)]})
        self.assertEqual(self.run_eval(rest, {"products": []})["alerts"], 0)

    def test_default_store_fetcher_uses_committed_names_with_sample_fallback(self):
        seen = []
        scraper = ModuleType("scrape_uniqlo")
        scraper.SAMPLE_STORE_KEYWORDS = ("Sample",)
        scraper.fetch_store_stock = lambda session, l2_id, price_group, keywords: seen.append(keywords) or []
        curl_cffi = ModuleType("curl_cffi")
        curl_cffi.requests = SimpleNamespace(Session=lambda **kwargs: object())

        with patch.dict(sys.modules, {"scrape_uniqlo": scraper, "curl_cffi": curl_cffi}):
            with tempfile.TemporaryDirectory() as tmp:
                data_dir = Path(tmp)
                (data_dir / "stores.json").write_text('[{"name": "Alpha"}, {"name": "Beta"}]')
                ew.default_store_fetcher(data_dir)("L1", "00")
                self.assertEqual(seen.pop(), ("Alpha", "Beta"))

                ew.default_store_fetcher(data_dir / "missing")("L1", "00")
                self.assertEqual(seen.pop(), ("Sample",))


if __name__ == "__main__":
    unittest.main()
