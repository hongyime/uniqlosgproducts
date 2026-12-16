"""Unit tests for store-stock shard selection + merge combine logic.
No network. Run: python -m unittest discover -s scripts/tests
"""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import fetch_store_stock_shard as shard
import merge_store_stock as merge


def product(category, pid, pg, l2s):
    return {"category": category, "productId": pid, "priceGroup": pg,
            "variants": [{"l2Id": l2} for l2 in l2s]}


class SelectL2IdsTests(unittest.TestCase):
    def test_dedupes_within_category_first_price_group_wins(self):
        payload = {"products": [
            product("women", "E1", "00", ["L1", "L2"]),
            product("women", "E1", "01", ["L1", "L3"]),
            product("men", "E1", "00", ["L9"]),
        ]}
        self.assertEqual(shard.select_l2ids(payload, "women"),
                         {"L1": "00", "L2": "00", "L3": "01"})

    def test_status_char_mapping(self):
        self.assertEqual(shard.status_char("IN_STOCK"), "I")
        self.assertEqual(shard.status_char("LOW_STOCK"), "L")
        self.assertEqual(shard.status_char("STOCK_OUT"), "O")
        self.assertEqual(shard.status_char("NG_STORE"), "N")
        self.assertEqual(shard.status_char(None), "N")


class SelectAllTests(unittest.TestCase):
    def test_global_unique_sorted_first_price_group_wins(self):
        payload = {"products": [
            product("women", "E1", "01", ["L2", "L1"]),
            product("men", "E1", "00", ["L1", "L3"]),
            product("kids", "E2", "00", ["L4"]),
        ]}
        got = shard.select_all_l2ids(payload)
        self.assertEqual(got, {"L1": "01", "L2": "01", "L3": "00", "L4": "00"})
        self.assertEqual(list(got), ["L1", "L2", "L3", "L4"])


class PreviousStockTests(unittest.TestCase):
    def test_position_lookup_and_missing_cases(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "store-stock.json"
            self.assertEqual(shard.previous_stock(path, "111"), ({}, -1))
            path.write_text(json.dumps({
                "stores": [{"storeId": "111"}, {"storeId": "222"}],
                "stock": {"L1": "NI"},
            }), encoding="utf-8")
            stock, pos = shard.previous_stock(path, "222")
            self.assertEqual((pos, stock["L1"]), (1, "NI"))
            self.assertEqual(shard.previous_stock(path, "999"), ({}, -1))


class CombineTests(unittest.TestCase):
    STORES = [{"locationId": "111", "name": "Alpha", "latitude": "1", "longitude": "2"},
              {"locationId": "222", "name": "Beta", "latitude": "3", "longitude": "4"}]

    def test_combines_shards_aligned_to_store_order(self):
        shards = [
            ({"storeId": "222", "storeName": "Beta", "category": "women"},
             [{"l2Id": "L1", "char": "I"}, {"l2Id": "L2", "char": "O"}]),
            ({"storeId": "111", "storeName": "Alpha", "category": "women"},
             [{"l2Id": "L1", "char": "L"}]),
        ]
        merged = merge.combine(shards, self.STORES)
        # Alpha is index 0, Beta index 1 in stores order.
        self.assertEqual(merged["stock"]["L1"], "LI")
        self.assertEqual(merged["stock"]["L2"], "-O")
        self.assertEqual([s["name"] for s in merged["stores"]], ["Alpha", "Beta"])
        self.assertEqual(len(merged["coverage"]), 2)

    def test_unknown_store_raises(self):
        shards = [({"storeId": "999", "storeName": "Ghost", "category": "women"},
                   [{"l2Id": "L1", "char": "I"}])]
        with self.assertRaises(ValueError):
            merge.combine(shards, self.STORES)


if __name__ == "__main__":
    unittest.main()
