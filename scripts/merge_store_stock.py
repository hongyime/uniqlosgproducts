#!/usr/bin/env python3
"""Merge store-stock sweep shards into data/store-stock.json.

Compact output: one character per store per l2Id (I/L/O/N/-), aligned to
the stores array order (stores.json order). ~1-2 MB for the full catalogue,
lazily fetched by the viewer only when a product detail is opened.
Refuses to merge unless every shard meta present is marked complete;
coverage is reported in the output so partial dispatches are visible.
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path


def combine(shards: list[tuple[dict, list[dict]]], stores: list[dict]) -> dict:
    order = {str(s.get("locationId")): i for i, s in enumerate(stores)}
    stock: dict[str, list[str]] = {}
    coverage = []
    for meta, rows in shards:
        store_id = str(meta["storeId"])
        pos = order.get(store_id)
        if pos is None:
            raise ValueError(f"shard storeId {store_id} not in stores.json")
        coverage.append({"store": meta.get("storeName"), "category": meta.get("category"),
                         "storeId": store_id, "rows": len(rows)})
        for row in rows:
            l2_id = str(row["l2Id"])
            chars = stock.setdefault(l2_id, ["-"] * len(stores))
            chars[pos] = str(row["char"])
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "stores": [
            {"storeId": str(s.get("locationId")), "name": s.get("name"),
             "latitude": s.get("latitude"), "longitude": s.get("longitude")}
            for s in stores
        ],
        "coverage": coverage,
        "stock": {l2: "".join(chars) for l2, chars in sorted(stock.items())},
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--shards-dir", type=Path, required=True)
    parser.add_argument("--data-dir", type=Path, default=Path(__file__).resolve().parents[1] / "data")
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()

    stores = json.loads((args.data_dir / "stores.json").read_text(encoding="utf-8"))
    shards = []
    for meta_path in sorted(args.shards_dir.glob("*.meta.json")):
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        if not meta.get("complete"):
            raise SystemExit(f"incomplete shard (no complete meta): {meta_path}")
        jsonl = meta_path.with_name(meta_path.name.replace(".meta.json", ".jsonl"))
        rows = [json.loads(line) for line in jsonl.read_text(encoding="utf-8").splitlines() if line.strip()]
        if len(rows) != meta.get("rows"):
            raise SystemExit(f"shard row count mismatch: {meta_path} {len(rows)} != {meta.get('rows')}")
        shards.append((meta, rows))
    if not shards:
        raise SystemExit(f"no shards found in {args.shards_dir}")

    merged = combine(shards, stores)
    expected_l2 = len({
        str(v.get("l2Id"))
        for p in json.loads((args.data_dir / "latest.json").read_text(encoding="utf-8")).get("products") or []
        for v in p.get("variants") or []
    })
    fraction = (len(merged["stock"]) / expected_l2) if expected_l2 else 0.0
    merged["coverage_fraction"] = round(fraction, 4)
    if fraction < 0.5:
        raise SystemExit(f"coverage too low ({fraction:.2f} of {expected_l2} l2Ids); refusing partial sweep")
    out = args.out or (args.data_dir / "store-stock.json")
    out.write_text(json.dumps(merged, separators=(",", ":")), encoding="utf-8")
    print(json.dumps({"shards": len(shards), "l2ids": len(merged["stock"]), "out": str(out)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
