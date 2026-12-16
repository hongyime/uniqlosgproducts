#!/usr/bin/env python3
"""One sweep shard: per-store stock for every variant in one category.

Runs as one of 120 matrix jobs (30 stores x 4 categories) in
store_stock_sweep.yml. Serial inside the shard (courtesy pace inherited
from scrape_uniqlo.get_result: 0.7s + jitter per call). Writes one JSONL
row per variant as it goes (flush per row, so a killed job still uploads
partial evidence via the always() artifact step — but merge requires the
complete meta, so partial shards never reach main).

Endpoint (resolved 2026-12-14, research doc §7):
GET /l2s/{l2Id}/stores?keyword={full store name}&unit=km&priceGroup={pg}
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import scrape_uniqlo as sq
from curl_cffi import requests

STATUS_CHARS = {"IN_STOCK": "I", "LOW_STOCK": "L", "STOCK_OUT": "O", "NG_STORE": "N"}


def status_char(status: object) -> str:
    return STATUS_CHARS.get(str(status), "N")


def select_all_l2ids(payload: dict) -> dict[str, str]:
    """Global unique l2Id -> priceGroup (first occurrence), sorted by l2Id.

    Women/men copies of a shared listing carry identical l2Ids, so the
    catalogue-wide sweep dedupes across categories (27,640 unique of
    33,638 variant rows measured 2026-12-15).
    """
    seen: dict[str, str] = {}
    for p in payload.get("products") or []:
        for v in p.get("variants") or []:
            l2_id = str(v.get("l2Id"))
            if l2_id and l2_id not in seen:
                seen[l2_id] = str(p.get("priceGroup"))
    return {k: seen[k] for k in sorted(seen)}


def select_l2ids(payload: dict, category: str) -> dict[str, str]:
    """Unique l2Id -> priceGroup (first occurrence) for one category."""
    seen: dict[str, str] = {}
    for p in payload.get("products") or []:
        if str(p.get("category")) != category:
            continue
        for v in p.get("variants") or []:
            l2_id = str(v.get("l2Id"))
            if l2_id and l2_id not in seen:
                seen[l2_id] = str(p.get("priceGroup"))
    return seen


def previous_stock(path: Path, store_id: str) -> tuple[dict, int]:
    """(stock map, this store's index) from the last merged store-stock.json.

    Returns ({}, -1) when absent/unreadable/the store is new — caller then
    fetches everything live.
    """
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}, -1
    ids = [str(s.get("storeId")) for s in data.get("stores") or []]
    if store_id not in ids:
        return {}, -1
    return data.get("stock") or {}, ids.index(store_id)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--store-index", type=int, required=True)
    parser.add_argument("--chunk-index", type=int, required=True)
    parser.add_argument("--chunk-size", type=int, default=4000)
    parser.add_argument("--recheck-ng", action="store_true",
                        help="re-fetch pairs recorded NG_STORE last sweep (auto on Mondays)")
    parser.add_argument("--data-dir", type=Path, default=Path(__file__).resolve().parents[1] / "data")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--meta-out", type=Path, required=True)
    args = parser.parse_args()

    payload = json.loads((args.data_dir / "latest.json").read_text(encoding="utf-8"))
    stores = json.loads((args.data_dir / "stores.json").read_text(encoding="utf-8"))
    store = stores[args.store_index]
    store_id = str(store.get("locationId"))
    store_name = str(store.get("name"))
    all_l2ids = select_all_l2ids(payload)
    start = args.chunk_index * args.chunk_size
    selected = dict(list(all_l2ids.items())[start:start + args.chunk_size])

    # Store endpoint is latency-bound (~0.6s); trimmed delay keeps per-IP rate
    # near the proven catalogue pace while retries/backoff still absorb refusals.
    sq.REQUEST_DELAY_SECONDS = 0.2
    session = requests.Session(impersonate="chrome")
    prev_stock, prev_pos = previous_stock(args.data_dir / "store-stock.json", store_id)
    recheck_ng = args.recheck_ng or datetime.now(timezone.utc).weekday() == 0
    skipped_ng = 0
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8") as fh:
        for i, (l2_id, price_group) in enumerate(sorted(selected.items())):
            encoded = prev_stock.get(l2_id, "")
            if not recheck_ng and 0 <= prev_pos < len(encoded) and encoded[prev_pos] == "N":
                char = "N"
                skipped_ng += 1
            else:
                rows = sq.fetch_store_stock(session, l2_id, price_group, (store_name,))
                char = status_char(rows[0]["stockStatus"]) if rows else "-"
            fh.write(json.dumps({"l2Id": l2_id, "char": char}) + "\n")
            fh.flush()
            if (i + 1) % 500 == 0:
                print(f"shard store{args.store_index}/chunk{args.chunk_index} ({store_name}): {i + 1}/{len(selected)}", flush=True)
    meta = {
        "storeIndex": args.store_index,
        "storeId": store_id,
        "storeName": store_name,
        "chunkIndex": args.chunk_index,
        "chunkSize": args.chunk_size,
        "complete": True,
        "rows": len(selected),
        "skippedNg": skipped_ng,
        "recheckNg": recheck_ng,
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }
    args.meta_out.write_text(json.dumps(meta, indent=1), encoding="utf-8")
    print(json.dumps(meta))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
