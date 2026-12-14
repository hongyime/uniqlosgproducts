#!/usr/bin/env python3
"""Daily UniQlo SG snapshot: catalogue listing + per-variant price/stock + store list.

Writes data/latest.json (tracked), data/stores.json (tracked) and a dated
data/snapshots/<date>.json (gitignored). Photo rule: keep the first images.main
entry WITHOUT a model[] array (packshot); on-model shots carry model[] and are dropped.
See docs/research/04 in this repo for the full probe notes.

Idempotency/resume: a full (non-smoke) run appends each finished product to
data/checkpoint-<date>.jsonl and resumes from it after a failure, so a crashed
or refused run never loses completed work and never duplicates a product.
latest.json/stores.json/snapshot are written atomically (tmp + os.replace) and
products are sorted before writing, so re-running over unchanged API data
yields identical output except generated_at. A successful full run deletes
its checkpoint; smoke runs (--max-products) never read or write checkpoints
used by full runs.
"""
from __future__ import annotations

import argparse
import json
import os
import random
import time
import urllib.parse
from collections import Counter
from datetime import date, datetime, timezone
from pathlib import Path

from curl_cffi import requests

import history

API = "https://www.uniqlo.com/sg/api/commerce/v5/en/products"
STORES_API = "https://www.uniqlo.com/sg/api/commerce/v5/en/l2s"
STORES_URL = "https://map.uniqlo.com/sg/api/storelocator/v1/en/stores"
# Only the API client-id header is set manually. curl_cffi's impersonate
# target supplies a self-consistent fingerprint + header set (UA, Accept,
# Sec-Fetch-*, ordering); overriding any of them desyncs UA from the TLS/H2
# fingerprint, which Akamai scores as a browser-version mismatch. Never
# hardcode a User-Agent here. One fixed target for the whole run; never
# randomize fingerprints per request.
HEADERS = {"x-fr-clientid": "uq.sg.web-spa"}
CATEGORIES = {"women": 5855, "men": 5856, "kids": 5857, "baby": 5858}
PAGE_SIZE = 100
MAX_ATTEMPTS = 4
REQUEST_DELAY_SECONDS = 0.7


def get_result(session: requests.Session, url: str) -> dict:
    """GET one API result, retrying transient refusals with backoff + jitter.

    Akamai refusals surface as HTTP errors or HTTP 200 with status != "ok";
    both are retried a bounded number of times with exponential backoff and
    jitter, then raised loudly. Every call in the run is serial; a small
    polite delay after each success keeps the daily volume courtesy-level.
    """
    last_exc: Exception | None = None
    for attempt in range(1, MAX_ATTEMPTS + 1):
        retry_after = 0.0
        try:
            resp = session.get(url, headers=HEADERS, timeout=30)
            raw_retry_after = (resp.headers or {}).get("Retry-After")
            if raw_retry_after:
                retry_after = float(raw_retry_after)
            resp.raise_for_status()
            payload = resp.json()
        except Exception as exc:  # transient transport/HTTP refusal: retry below
            last_exc = exc
        else:
            if payload.get("status") == "ok":
                time.sleep(REQUEST_DELAY_SECONDS + random.uniform(0, REQUEST_DELAY_SECONDS))
                return payload["result"]
            last_exc = RuntimeError(
                f"API refusal for {url}: {json.dumps(payload.get('error'))[:300]}"
            )
        if attempt < MAX_ATTEMPTS:
            # Retry-After is a floor; otherwise full-jitter exponential backoff, capped.
            time.sleep(max(retry_after, random.uniform(0, min(60.0, 2.0 ** attempt))))
    raise RuntimeError(f"API failed after {MAX_ATTEMPTS} attempts: {url}") from last_exc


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
    # Last resort (measured 2026-12-13: 9 listings have only on-model main/sub
    # shots): colour chip crops are garment-only swatches, still human-free.
    chip = images.get("chip") or {}
    entries = chip.values() if isinstance(chip, dict) else chip if isinstance(chip, list) else []
    for entry in entries:
        if isinstance(entry, str) and entry:
            return entry
        if isinstance(entry, dict) and entry.get("image"):
            return entry["image"]
    return None


def product_key(item: dict) -> tuple[str, str]:
    return (str(item.get("productId")), str(item.get("priceGroup")))


def catalogue_key(category: object, item: dict) -> tuple[str, str, str]:
    # Catalogue identity includes department: the same (productId, priceGroup)
    # can be listed under both women and men (308 shared listings measured
    # 2026-12-13); keying without category silently drops the later copies.
    pid, pg = product_key(item)
    return (str(category), pid, pg)


def dedupe_listing(items: list[dict]) -> list[dict]:
    """Drop repeated (productId, priceGroup) listings (pagination shifts can repeat rows)."""
    seen: set[tuple[str, str]] = set()
    out: list[dict] = []
    for item in items:
        key = product_key(item)
        if key in seen:
            continue
        seen.add(key)
        out.append(item)
    return out


def fetch_listing(
    session: requests.Session, path_id: int, max_products: int | None
) -> tuple[list[dict], int]:
    """Paginate one category path until offset covers the API-reported total.

    The total is re-read on every page, so a catalogue that grows or shrinks
    mid-run still terminates at the freshest total. Returns (items, total).
    """
    items: list[dict] = []
    offset = 0
    total = 0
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
            return items, total


def fetch_variants(session: requests.Session, product_id: str, price_group: str,
                   color_names: dict[str, str] | None = None) -> list[dict]:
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
        color_code = (v.get("color") or {}).get("displayCode")
        variants.append(
            {
                "l2Id": l2_id,
                "color": color_code,
                "colorName": (color_names or {}).get(str(color_code)) if color_code is not None else None,
                "size": (v.get("size") or {}).get("displayCode"),
                "statusCode": stock.get("statusCode"),
                "quantity": stock.get("quantity"),
                "backInStock": stock.get("backInStock"),
                "price": (guest.get("base") or {}).get("value"),
                "promo": (guest.get("promo") or {}).get("value") if guest.get("promo") else None,
            }
        )
    return variants


SAMPLE_STORE_KEYWORDS = ("ION Orchard", "Orchard Central", "Bugis+", "VivoCity", "Tampines Mall")


def fetch_store_stock(session: requests.Session, l2_id: str, price_group: str,
                      keywords: tuple[str, ...] = SAMPLE_STORE_KEYWORDS) -> list[dict]:
    # Per-store availability (resolved 2026-12-14, see research doc §7):
    # GET /l2s/{l2Id}/stores?keyword={full store name}&unit=km&priceGroup={pg}
    # keyword is REQUIRED and must be a full store name (absent, single-char,
    # or substring keywords return HTTP 400). Response stores carry
    # storeId in storelocator locationId space — join stores.json on that.
    merged: dict[str, dict] = {}
    for keyword in keywords:
        url = (
            f"{STORES_API}/{l2_id}/stores"
            f"?keyword={urllib.parse.quote_plus(keyword)}&unit=km&priceGroup={price_group}&limit=5&httpFailure=true"
        )
        result = get_result(session, url)
        for st in result.get("stores") or []:
            store_id = str(st.get("storeId"))
            merged[store_id] = {
                "storeId": store_id,
                "storeName": st.get("storeName"),
                "stockStatus": st.get("stockStatus"),
            }
    return [merged[k] for k in sorted(merged, key=lambda s: str(merged[s]["storeName"]))]


def checkpoint_path(data_dir: Path, *, smoke: bool) -> Path:
    suffix = ".smoke" if smoke else ""
    return data_dir / f"checkpoint-{date.today().isoformat()}{suffix}.jsonl"


def load_checkpoint(path: Path) -> dict[tuple[str, str, str], dict]:
    """Load finished products from a previous interrupted run.

    A trailing partial line (crash mid-append) is skipped, never fatal.
    """
    done: dict[tuple[str, str, str], dict] = {}
    if not path.exists():
        return done
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            record = json.loads(line)
            done[catalogue_key(record.get("category"), record)] = record
        except (json.JSONDecodeError, KeyError, TypeError, AttributeError):
            continue
    return done


def append_checkpoint(path: Path, product: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(product, ensure_ascii=False) + "\n")
        fh.flush()


def atomic_write_json(path: Path, payload: object, *, indent: int | None = None) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=indent), encoding="utf-8")
    os.replace(tmp, path)


def load_previous_latest(path: Path) -> dict | None:
    """Read the pre-run latest.json for delta comparison; None if missing/corrupt."""
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, TypeError):
        return None
    return payload if isinstance(payload, dict) else None


def record_history(data_dir: Path, previous: dict | None, current: dict, run_date: str) -> None:
    """Append deltas vs the previous latest.json into history.jsonl (best-effort).

    A missing/corrupt previous payload starts a fresh history (every current
    product recorded as added). History is auxiliary: never fail a successful
    scrape because of it.
    """
    if previous is None:
        previous = {"products": []}
    try:
        deltas = history.compute_deltas(previous, current, run_date)
        history.append_history(data_dir / "history.jsonl", deltas, run_date)
    except Exception as exc:  # auxiliary store; a successful scrape must still stand
        print(f"history: skipped ({exc})")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-products", type=int, default=None, help="per-category smoke limit")
    parser.add_argument("--store-stock-sample", type=int, default=0,
                        help="also fetch per-store stock for the first N products per category (sampled flagship stores; default off)")
    parser.add_argument("--data-dir", type=Path, default=Path(__file__).resolve().parents[1] / "data")
    args = parser.parse_args()

    smoke = args.max_products is not None
    ckpt = checkpoint_path(args.data_dir, smoke=smoke)
    done: dict[tuple[str, str, str], dict] = {} if smoke else load_checkpoint(ckpt)
    if done:
        print(f"resuming: {len(done)} products already checkpointed")

    session = requests.Session(impersonate="chrome")
    kept: dict[tuple[str, str, str], dict] = {}
    store_cache: dict[str, list[dict]] = {}
    global_color_names: dict[str, str] = {}
    totals: dict[str, int] = {}
    category_order = {name: i for i, name in enumerate(CATEGORIES)}
    for category, path_id in CATEGORIES.items():
        items, total = fetch_listing(session, path_id, args.max_products)
        totals[category] = total
        sampled_in_category = 0
        for item in dedupe_listing(items):
            key = catalogue_key(category, item)
            if key in kept:
                continue
            if key in done:
                kept[key] = done[key]
                continue
            # Listing colors[] is a subset per product, but codes repeat
            # catalogue-wide: accumulate globally so later products inherit
            # names learned from earlier listings (measured subset gaps
            # affected 233 products when keyed per-product, 2026-12-14).
            global_color_names.update({
                str(c.get("displayCode")): c.get("name")
                for c in (item.get("colors") or [])
                if isinstance(c, dict) and c.get("displayCode") and c.get("name")
            })
            product = {
                "productId": key[1],
                "priceGroup": key[2],
                "name": item.get("name"),
                "category": category,
                "photo": packshot(item),
                "storeStockOnly": item.get("storeStockOnly"),
                "variants": fetch_variants(session, key[1], key[2], global_color_names),
            }
            if args.store_stock_sample and sampled_in_category < args.store_stock_sample:
                sampled_in_category += 1
                for variant in product["variants"]:
                    l2_id = str(variant["l2Id"])
                    if l2_id not in store_cache:
                        store_cache[l2_id] = fetch_store_stock(session, l2_id, key[2])
                    if store_cache[l2_id]:
                        variant["storeStock"] = store_cache[l2_id]
            kept[key] = product
            append_checkpoint(ckpt, product)

    products = sorted(
        kept.values(),
        key=lambda p: (category_order.get(str(p.get("category")), 99), str(p["productId"]), str(p["priceGroup"])),
    )
    counts = dict(Counter(str(p["category"]) for p in products))
    stores = get_result(session, f"{STORES_URL}?limit=30&offset=0").get("stores") or []
    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "counts": counts,
        "listing_totals": totals,
        "stores": stores,
        "products": products,
    }
    args.data_dir.mkdir(parents=True, exist_ok=True)
    previous = load_previous_latest(args.data_dir / "latest.json")
    atomic_write_json(args.data_dir / "latest.json", payload, indent=1)
    atomic_write_json(args.data_dir / "stores.json", stores, indent=1)
    snapshots = args.data_dir / "snapshots"
    snapshots.mkdir(exist_ok=True)
    atomic_write_json(snapshots / f"{date.today().isoformat()}.json", payload)
    if not smoke:
        record_history(args.data_dir, previous, payload, date.today().isoformat())
        ckpt.unlink(missing_ok=True)
    with_photo = sum(1 for p in products if p["photo"])
    print(f"products={len(products)} counts={counts} listing_totals={totals} stores={len(stores)} packshot={with_photo}/{len(products)}")


if __name__ == "__main__":
    main()
