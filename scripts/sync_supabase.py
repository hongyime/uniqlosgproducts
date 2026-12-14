#!/usr/bin/env python3
"""Mirror the daily catalogue snapshot into Supabase Postgres via PostgREST.

Reads data/latest.json + data/stores.json + data/history.jsonl (the git-tracked
snapshot that Vercel serves) and upserts them into the public.products /
variants / stores / history_events tables (see
supabase/migrations/20261213_catalogue_schema.sql).

Auth: SUPABASE_URL + SUPABASE_SECRET_KEY from the environment only (the
secret/service key bypasses RLS for writes; the publishable/anon key gets
read-only access via RLS policies). Stdlib only (urllib) so the daily
workflow needs no new dependency. Safe to re-run: upserts are keyed,
stale products (last_seen before the snapshot date) are deleted, and
history inserts ignore duplicates.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

BATCH_SIZE = 500
ROOT = Path(__file__).resolve().parents[1]


class Rest:
    def __init__(self, base_url: str, secret_key: str):
        self.base = base_url.rstrip("/")
        self.key = secret_key

    def request(self, method: str, path: str, *, query: str = "", body=None, prefer: str = "") -> object:
        url = f"{self.base}/rest/v1/{path}" + (f"?{query}" if query else "")
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(url, data=data, method=method)
        req.add_header("apikey", self.key)
        req.add_header("Authorization", f"Bearer {self.key}")
        req.add_header("Content-Type", "application/json")
        if prefer:
            req.add_header("Prefer", prefer)
        with urllib.request.urlopen(req, timeout=60) as resp:
            raw = resp.read().decode()
            return json.loads(raw) if raw else None

    def upsert(self, table: str, rows: list[dict], on_conflict: str, *, ignore_duplicates: bool = False) -> int:
        if not rows:
            return 0
        prefer = "resolution=ignore-duplicates" if ignore_duplicates else "resolution=merge-duplicates"
        for start in range(0, len(rows), BATCH_SIZE):
            chunk = rows[start:start + BATCH_SIZE]
            self.request("POST", table, query=f"on_conflict={on_conflict}", body=chunk, prefer=prefer)
        return len(rows)

    def fetch(self, table: str, select: str) -> list[dict]:
        return self.request("GET", table, query=f"select={select}&limit=100000") or []

    def delete_where(self, table: str, filt: str) -> None:
        self.request("DELETE", table, query=filt)


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def product_rows(payload: dict, existing_first_seen: dict, snapshot_date: str) -> list[dict]:
    snapshot_at = str(payload.get("generated_at") or "")
    rows = []
    for p in payload["products"]:
        key = (str(p.get("category")), str(p.get("productId")), str(p.get("priceGroup")))
        rows.append({
            "category": key[0],
            "product_id": key[1],
            "price_group": key[2],
            "name": p.get("name"),
            "photo_url": p.get("photo"),
            "store_stock_only": p.get("storeStockOnly"),
            "first_seen": existing_first_seen.get(key, snapshot_date),
            "last_seen": snapshot_date,
            "snapshot_at": snapshot_at or None,
        })
    return rows


def variant_rows(payload: dict) -> list[dict]:
    snapshot_at = str(payload.get("generated_at") or "") or None
    rows = []
    for p in payload["products"]:
        for v in p.get("variants") or []:
            rows.append({
                "category": str(p.get("category")),
                "l2_id": str(v.get("l2Id")),
                "product_id": str(p.get("productId")),
                "price_group": str(p.get("priceGroup")),
                "color": v.get("color"),
                "color_name": v.get("colorName"),
                "size": v.get("size"),
                "status_code": v.get("statusCode"),
                "quantity": v.get("quantity"),
                "back_in_stock": v.get("backInStock"),
                "price": v.get("price"),
                "promo": v.get("promo"),
                "snapshot_at": snapshot_at,
            })
    return rows


def store_rows(stores: list[dict]) -> list[dict]:
    rows = []
    for s in stores:
        def as_float(value: object) -> float | None:
            try:
                return float(value)  # type: ignore[arg-type]
            except (TypeError, ValueError):
                return None

        rows.append({
            "store_id": str(s.get("id")),
            "name": s.get("name"),
            "address": s.get("address"),
            "latitude": as_float(s.get("latitude")),
            "longitude": as_float(s.get("longitude")),
            "raw": s,
        })
    return rows


def history_rows(path: Path) -> list[dict]:
    rows = []
    if not path.exists():
        return rows
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        e = json.loads(line)
        rows.append({
            "event_date": e.get("date"),
            "category": e.get("category") or "",
            "product_id": str(e.get("productId")),
            "price_group": str(e.get("priceGroup")),
            "l2_id": str(e.get("l2Id") or ""),
            "field": e.get("field"),
            "from_value": e.get("from"),
            "to_value": e.get("to"),
        })
    return rows


def sync(rest: Rest, data_dir: Path, *, dry_run: bool = False) -> dict:
    payload = load_json(data_dir / "latest.json")
    snapshot_date = str(payload.get("generated_at", ""))[:10]
    stores = load_json(data_dir / "stores.json")
    existing = [] if dry_run else rest.fetch("products", "category,product_id,price_group,first_seen")
    first_seen = {
        (str(r["category"]), str(r["product_id"]), str(r["price_group"])): str(r["first_seen"])
        for r in existing
    }
    products = product_rows(payload, first_seen, snapshot_date)
    variants = variant_rows(payload)
    store_rs = store_rows(stores)
    history_rs = history_rows(data_dir / "history.jsonl")
    summary = {"products": len(products), "variants": len(variants),
               "stores": len(store_rs), "history_events": len(history_rs),
               "snapshot_date": snapshot_date, "dry_run": dry_run}
    if dry_run:
        return summary
    rest.upsert("products", products, "category,product_id,price_group")
    rest.upsert("variants", variants, "category,product_id,price_group,l2_id")
    rest.upsert("stores", store_rs, "store_id")
    # Mirror history.jsonl replace-day semantics: clear today, then insert.
    rest.delete_where("history_events", f"event_date=eq.{snapshot_date}")
    rest.upsert("history_events", history_rs,
                "event_date,category,product_id,price_group,l2_id,field",
                ignore_duplicates=True)
    # Sweep ghosts: rows not stamped by this snapshot (older snapshot_at, or
    # never stamped by a pre-snapshot_at sync). Variants cascade with products,
    # and the variants sweep also catches stale rows inside surviving products.
    snapshot_at = str(payload.get("generated_at") or "")
    if snapshot_at:
        import urllib.parse
        quoted = urllib.parse.quote(snapshot_at, safe="")
        rest.delete_where("products", f"snapshot_at=lt.{quoted}")
        rest.delete_where("variants", f"snapshot_at=lt.{quoted}")
    rest.delete_where("products", "snapshot_at=is.null")
    rest.delete_where("variants", "snapshot_at=is.null")
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=ROOT / "data")
    parser.add_argument("--dry-run", action="store_true", help="load + shape rows, write nothing")
    args = parser.parse_args()
    url = os.environ.get("SUPABASE_URL", "")
    key = os.environ.get("SUPABASE_SECRET_KEY", "")
    if not args.dry_run and (not url or not key):
        print("SUPABASE_URL / SUPABASE_SECRET_KEY not set; skipping sync", file=sys.stderr)
        return 0
    rest = Rest(url or "https://example.invalid", key or "dry-run")
    summary = sync(rest, args.data_dir, dry_run=True) if args.dry_run else sync(rest, args.data_dir)
    print(json.dumps(summary))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
