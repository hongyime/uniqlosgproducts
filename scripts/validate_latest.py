#!/usr/bin/env python3
"""Validate data/latest.json against the catalogue data contract.

Exit 1 (fail loudly, commit nothing) on contract breaks; exit 0 prints a
one-line summary. This is the pre-commit gate for the daily scrape: the
thresholds are catastrophic-failure floors, not quality targets — the
baseline run tunes them (see PLAN.md tickets on data-contract maturity).
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

CATEGORIES = {"women", "men", "kids", "baby"}
# Baseline 2026-12-13 measured 1692/1699 = 0.9959 packshot coverage; 0.98
# leaves headroom for daily catalogue churn while still catching collapse.
MIN_PACKSHOT_COVERAGE = 0.98
MAX_EMPTY_VARIANT_RATE = 0.05


def validate(payload: dict, *, check_totals: bool = True) -> list[str]:
    errors: list[str] = []
    products = payload.get("products")
    counts = payload.get("counts") or {}
    if not isinstance(products, list) or not products:
        return ["products missing or empty"]
    if set(counts) != CATEGORIES:
        errors.append(f"counts categories {sorted(counts)} != {sorted(CATEGORIES)}")
    if sum(counts.values()) != len(products):
        errors.append(f"sum(counts)={sum(counts.values())} != len(products)={len(products)}")
    if Counter(str(p.get("category")) for p in products) != Counter(counts):
        errors.append("per-category product counts do not match counts map")
    listing_totals = payload.get("listing_totals")
    if check_totals and listing_totals and Counter(counts) != Counter(listing_totals):
        errors.append(f"counts {dict(counts)} do not reconcile with listing_totals (catalogue loss?)" )
    keys = [(str(p.get("category")), str(p.get("productId")), str(p.get("priceGroup"))) for p in products]
    if len(set(keys)) != len(keys):
        errors.append("duplicate (category, productId, priceGroup) keys present")
    if any(not p.get("productId") or not p.get("name") for p in products):
        errors.append("products with missing productId or name")
    with_photo = sum(1 for p in products if p.get("photo"))
    coverage = with_photo / len(products)
    if coverage < MIN_PACKSHOT_COVERAGE:
        errors.append(f"packshot coverage {coverage:.3f} < {MIN_PACKSHOT_COVERAGE}")
    empty_variants = sum(1 for p in products if not p.get("variants"))
    if empty_variants / len(products) > MAX_EMPTY_VARIANT_RATE:
        errors.append(f"empty-variants rate {empty_variants}/{len(products)} above {MAX_EMPTY_VARIANT_RATE}")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path, nargs="?", default=Path(__file__).resolve().parents[1] / "data" / "latest.json")
    parser.add_argument("--min-products", type=int, default=0,
                        help="fail if fewer products than this (catastrophic-shrink guard for full runs)")
    parser.add_argument("--skip-totals", action="store_true",
                        help="skip listing_totals reconciliation (smoke runs only; full runs must not skip)")
    args = parser.parse_args()
    payload = json.loads(args.path.read_text(encoding="utf-8"))
    errors = validate(payload, check_totals=not args.skip_totals)
    if len(payload.get("products") or []) < args.min_products:
        errors.append(f"products={len(payload.get('products') or [])} < --min-products {args.min_products}")
    products = payload.get("products") or []
    with_photo = sum(1 for p in products if p.get("photo"))
    print(
        f"validate: products={len(products)} counts={payload.get('counts')} "
        f"packshot={with_photo}/{len(products)} generated_at={payload.get('generated_at')}"
    )
    for error in errors:
        print(f"validate: FAIL {error}", file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
