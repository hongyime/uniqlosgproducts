#!/usr/bin/env python3
"""Daily UniQlo SG snapshot: catalogue listing + per-variant price/stock + store list.

Writes data/latest.json (tracked), data/stores.json (tracked) and a dated
data/snapshots/<date>.json (gitignored). Photo rule: keep the first images.main
entry WITHOUT a model[] array (packshot); on-model shots carry model[] and are dropped.
See docs/research/04 in theprawnresearch for the full probe notes.
"""
from __future__ import annotations

import argparse
import json
from datetime import date, datetime, timezone
from pathlib import Path

from curl_cffi import requests

API = "https://www.uniqlo.com/sg/api/commerce/v5/en/products"
STORES_URL = "https://map.uniqlo.com/sg/api/storelocator/v1/en/stores"
HEADERS = {
    "x-fr-clientid": "uq.sg.web-spa",
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Referer": "https://www.uniqlo.com/sg/en/",
}
CATEGORIES = {"women": 5855, "men": 5856, "kids": 5857, "baby": 5858}
PAGE_SIZE = 100


def get_result(session: requests.Session, url: str) -> dict:
    resp = session.get(url, headers=HEADERS, timeout=30)
    resp.raise_for_status()
    payload = resp.json()
    if payload.get("status") != "ok":
        raise RuntimeError(f"API refusal for {url}: {json.dumps(payload.get('error'))[:300]}")
    return payload["result"]


def packshot(item: dict) -> str | None:
    # Packshot = any image entry WITHOUT a model[] array. Many products (esp. womens)
    # have only on-model heroes in images.main; their packshots live in images.sub
    # entries with no model (live-probed 2026-12-13). Prefer main, fall back to sub.
    images = item.get("images") or {}
    main = images.get("main") or {}
    if isinstance(main, dict):
        for entry in main.values():
            if isinstance(entry, dict) and entry.get("image") and not entry.get("model"):
                return entry["image"]
    for entry in images.get("sub") or []:
        if isinstance(entry, dict) and entry.get("image") and not entry.get("model"):
            return entry["image"]
    return None


def fetch_listing(session: requests.Session, path_id: int, max_products: int | None) -> list[dict]:
    items: list[dict] = []
    offset = 0
    while True:
        result = get_result(
            session,
            f"{API}?path={path_id}&limit={PAGE_SIZE}&offset={offset}&httpFailure=true",
        )
        total = result["pagination"]["total"]
        batch = result.get("items") or []
        if max_products:
            batch = batch[: max(0, max_products - len(items))]
        items.extend(batch)
        offset += len(result.get("items") or [])
        if not batch or offset >= total or (max_products and len(items) >= max_products):
            return items


def fetch_variants(session: requests.Session, product_id: str, price_group: str) -> list[dict]:
    result = get_result(
        session,
        f"{API}/{product_id}/price-groups/{price_group}/l2s"
        "?withPrices=true&withStocks=true&includePreviousPrice=false&withMemberPricing=true&httpFailure=true",
    )
    stocks = result.get("stocks") or {}
    prices = result.get("prices") or {}
    variants = []
    for v in result.get("l2s") or []:
        l2_id = v.get("l2Id")
        stock = stocks.get(l2_id) or {}
        guest = (prices.get(l2_id) or {}).get("guest") or {}
        variants.append(
            {
                "l2Id": l2_id,
                "color": (v.get("color") or {}).get("displayCode"),
                "size": (v.get("size") or {}).get("displayCode"),
                "statusCode": stock.get("statusCode"),
                "quantity": stock.get("quantity"),
                "backInStock": stock.get("backInStock"),
                "price": (guest.get("base") or {}).get("value"),
                "promo": (guest.get("promo") or {}).get("value") if guest.get("promo") else None,
            }
        )
    return variants


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-products", type=int, default=None, help="per-category smoke limit")
    parser.add_argument("--data-dir", type=Path, default=Path(__file__).resolve().parents[1] / "data")
    args = parser.parse_args()

    session = requests.Session(impersonate="chrome")
    products: list[dict] = []
    seen: set[tuple[str, str]] = set()
    counts: dict[str, int] = {}
    for category, path_id in CATEGORIES.items():
        items = fetch_listing(session, path_id, args.max_products)
        counts[category] = len(items)
        for item in items:
            key = (str(item.get("productId")), str(item.get("priceGroup")))
            if key in seen:
                continue
            seen.add(key)
            products.append(
                {
                    "productId": key[0],
                    "priceGroup": key[1],
                    "name": item.get("name"),
                    "category": category,
                    "photo": packshot(item),
                    "storeStockOnly": item.get("storeStockOnly"),
                    "variants": fetch_variants(session, key[0], key[1]),
                }
            )

    stores = get_result(session, f"{STORES_URL}?limit=30&offset=0").get("stores") or []
    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "counts": counts,
        "stores": stores,
        "products": products,
    }
    args.data_dir.mkdir(parents=True, exist_ok=True)
    (args.data_dir / "latest.json").write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    (args.data_dir / "stores.json").write_text(json.dumps(stores, ensure_ascii=False, indent=1), encoding="utf-8")
    snapshots = args.data_dir / "snapshots"
    snapshots.mkdir(exist_ok=True)
    (snapshots / f"{date.today().isoformat()}.json").write_text(
        json.dumps(payload, ensure_ascii=False), encoding="utf-8"
    )
    with_photo = sum(1 for p in products if p["photo"])
    print(f"products={len(products)} counts={counts} stores={len(stores)} packshot={with_photo}/{len(products)}")


if __name__ == "__main__":
    main()
