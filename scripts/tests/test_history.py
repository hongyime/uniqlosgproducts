"""Unit tests for history.py: pure delta computation and idempotent jsonl store.
Stdlib unittest only; run: python -m unittest discover -s scripts/tests
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import history as h

DATE = "2026-12-13"


def variant(l2_id, price=39.9, promo=None, status="IN_STOCK"):
    return {"l2Id": l2_id, "price": price, "promo": promo, "statusCode": status}


def product(pid, variants=None, pg="00", category=""):
    return {"category": category, "productId": pid, "priceGroup": pg,
            "variants": variants if variants is not None else []}


def payload(*products):
    return {"products": list(products)}


class DeltaTests(unittest.TestCase):
    def test_no_change_produces_no_entries(self):
        p = payload(product("E1", [variant("L1")]))
        self.assertEqual(h.compute_deltas(p, p, DATE), [])

    def test_price_change(self):
        before = payload(product("E1", [variant("L1", price=39.9)]))
        after = payload(product("E1", [variant("L1", price=29.9)]))
        self.assertEqual(h.compute_deltas(before, after, DATE), [
            {"date": DATE, "category": "", "productId": "E1", "priceGroup": "00", "l2Id": "L1",
             "field": "price", "from": 39.9, "to": 29.9},
        ])

    def test_promo_start_and_end(self):
        plain = payload(product("E1", [variant("L1", promo=None)]))
        on_sale = payload(product("E1", [variant("L1", promo=19.9)]))
        self.assertEqual(h.compute_deltas(plain, on_sale, DATE), [
            {"date": DATE, "category": "", "productId": "E1", "priceGroup": "00", "l2Id": "L1",
             "field": "promo", "from": None, "to": 19.9},
        ])
        self.assertEqual(h.compute_deltas(on_sale, plain, DATE), [
            {"date": DATE, "category": "", "productId": "E1", "priceGroup": "00", "l2Id": "L1",
             "field": "promo", "from": 19.9, "to": None},
        ])

    def test_status_change_to_stock_out(self):
        before = payload(product("E1", [variant("L1", status="IN_STOCK")]))
        after = payload(product("E1", [variant("L1", status="STOCK_OUT")]))
        self.assertEqual(h.compute_deltas(before, after, DATE), [
            {"date": DATE, "category": "", "productId": "E1", "priceGroup": "00", "l2Id": "L1",
             "field": "statusCode", "from": "IN_STOCK", "to": "STOCK_OUT"},
        ])

    def test_new_product(self):
        before = payload(product("E1", [variant("L1")]))
        after = payload(product("E1", [variant("L1")]), product("E2", [variant("L2")]))
        self.assertEqual(h.compute_deltas(before, after, DATE), [
            {"date": DATE, "category": "", "productId": "E2", "priceGroup": "00", "field": "product_added"},
        ])

    def test_removed_product(self):
        before = payload(product("E1", [variant("L1")]), product("E2", [variant("L2")]))
        after = payload(product("E1", [variant("L1")]))
        self.assertEqual(h.compute_deltas(before, after, DATE), [
            {"date": DATE, "category": "", "productId": "E2", "priceGroup": "00", "field": "product_removed"},
        ])


    def test_same_product_in_two_categories_tracked_separately(self):
        # Regression (2026-12-13): 308 listings exist under both women and men;
        # a price change in men must not touch the women copy.
        before = payload(
            product("E1", [variant("L1", price=39.9)], category="women"),
            product("E1", [variant("L1", price=39.9)], category="men"),
        )
        after = payload(
            product("E1", [variant("L1", price=39.9)], category="women"),
            product("E1", [variant("L1", price=29.9)], category="men"),
        )
        self.assertEqual(h.compute_deltas(before, after, DATE), [
            {"date": DATE, "category": "men", "productId": "E1", "priceGroup": "00",
             "l2Id": "L1", "field": "price", "from": 39.9, "to": 29.9},
        ])


class StoreTests(unittest.TestCase):
    def test_same_date_replace_is_idempotent(self):
        deltas = h.compute_deltas(
            payload(product("E1", [variant("L1", price=39.9)])),
            payload(product("E1", [variant("L1", price=29.9)])),
            DATE,
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "history.jsonl"
            h.append_history(path, deltas, DATE)
            first = path.read_bytes()
            h.append_history(path, deltas, DATE)
            self.assertEqual(path.read_bytes(), first)
            self.assertEqual(h.load_history(path), deltas)
            self.assertFalse(Path(str(path) + ".tmp").exists())

    def test_replace_only_run_date_and_keep_others(self):
        older = {"date": "2026-12-12", "productId": "E1", "priceGroup": "00",
                 "l2Id": "L1", "field": "price", "from": 49.9, "to": 39.9}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "history.jsonl"
            h.append_history(path, [older], "2026-12-12")
            h.append_history(path, [{"date": DATE, "category": "", "productId": "E1", "priceGroup": "00",
                                     "field": "product_added"}], DATE)
            self.assertEqual([e["date"] for e in h.load_history(path)], ["2026-12-12", DATE])
            # Re-append a different delta for DATE: the old DATE entry is replaced.
            h.append_history(path, [{"date": DATE, "category": "", "productId": "E2", "priceGroup": "00",
                                     "field": "product_removed"}], DATE)
            self.assertEqual([(e["date"], e["productId"]) for e in h.load_history(path)],
                             [("2026-12-12", "E1"), (DATE, "E2")])

    def test_missing_and_corrupt_lines_tolerated(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "history.jsonl"
            self.assertEqual(h.load_history(path), [])
            path.write_text('{"date": "2026-12-12"}\nnot json\n{"bad": 1}\n', encoding="utf-8")
            self.assertEqual(len(h.load_history(path)), 2)


if __name__ == "__main__":
    unittest.main()
