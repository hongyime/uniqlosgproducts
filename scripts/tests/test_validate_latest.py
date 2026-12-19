"""Unit tests for validate_latest.validate(): catalogue data contract.
Stdlib unittest only; run: python -m unittest discover -s scripts/tests
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import validate_latest as vl

CATS = ["women", "men", "kids", "baby"]


def product(category, pid="E1", pg="00", photo="http://x/p.jpg"):
    return {"category": category, "productId": pid, "priceGroup": pg,
            "name": "P", "photo": photo, "variants": [{"l2Id": "L1"}]}


def payload(products):
    counts = {c: 0 for c in CATS}
    for p in products:
        counts[p["category"]] += 1
    return {"generated_at": "2026-12-13T00:00:00+00:00", "counts": counts, "products": products}


class ValidateTests(unittest.TestCase):
    def test_valid_one_per_category_passes(self):
        self.assertEqual(vl.validate(payload([product(c) for c in CATS])), [])

    def test_same_listing_in_two_categories_is_not_a_duplicate(self):
        # Regression (2026-12-13): 308 listings legitimately appear under both
        # women and men; identity is (category, productId, priceGroup).
        products = [product("women"), product("men"), product("kids", "E2"), product("baby", "E3")]
        self.assertEqual(vl.validate(payload(products)), [])

    def test_same_category_duplicate_fails(self):
        products = [product("women"), product("women"), product("men", "E2"),
                    product("kids", "E3"), product("baby", "E4")]
        self.assertTrue(any("duplicate" in e for e in vl.validate(payload(products))))

    def test_listing_totals_mismatch_fails(self):
        # Regression (2026-12-13): men silently lost 308 listings to a dedupe
        # key collision; counts must reconcile with API totals when present.
        p = payload([product(c) for c in CATS])
        p["listing_totals"] = {"women": 1, "men": 776, "kids": 1, "baby": 1}
        self.assertTrue(any("listing_totals" in e for e in vl.validate(p)))

    def test_skip_totals_waives_reconciliation_for_smoke(self):
        p = payload([product(c) for c in CATS])
        p["listing_totals"] = {"women": 892, "men": 794, "kids": 220, "baby": 141}
        self.assertEqual(vl.validate(p, check_totals=False), [])

    def test_packshot_coverage_floor_fails(self):
        products = [product(c) for c in CATS]
        products[0]["photo"] = None
        self.assertTrue(any("packshot coverage" in e for e in vl.validate(payload(products))))


if __name__ == "__main__":
    unittest.main()
