#!/usr/bin/env python3
"""Evaluate watchlist alerts against the daily snapshot (tickets T17-T19).

Runs in the daily data-sync workflow after the catalogue snapshot lands
on main: price-target hits, back-in-stock transitions (vs history.jsonl),
and per-store availability for store_alert watches (T16 path: one
/l2s/{l2Id}/stores call per store name, bounded by MAX_STORE_FETCHES).
Alerts land in public.alert_events (DB unique on watch+type+date is the
hard dedupe; Upstash Redis SET NX is an optional first line when
UPSTASH_REDIS_REST_URL/TOKEN are set — missing env fails open to the DB
constraint). No env for Supabase -> skip cleanly (exit 0).

Stdlib only, except the default store fetcher which lazily imports the
scraper (curl_cffi) — tests inject fakes for both REST and store fetches.
This module owns its small REST client (the catalogue mirror sync was
retired 2026-12-15; Supabase is identity/alerts only now).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

MAX_STORE_FETCHES = 2000
REDIS_TTL_SECONDS = 172800
BATCH_SIZE = 500


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


class Rest:
    """Minimal PostgREST client (secret key bypasses RLS for evaluator writes)."""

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

    def fetch(self, table: str, select: str) -> list[dict]:
        return self.request("GET", table, query=f"select={select}&limit=100000") or []

    def upsert(self, table: str, rows: list[dict], on_conflict: str, *, ignore_duplicates: bool = False) -> int:
        if not rows:
            return 0
        prefer = "resolution=ignore-duplicates" if ignore_duplicates else "resolution=merge-duplicates"
        for start in range(0, len(rows), BATCH_SIZE):
            self.request("POST", table, query=f"on_conflict={on_conflict}",
                         body=rows[start:start + BATCH_SIZE], prefer=prefer)
        return len(rows)


class RedisDedupe:
    """Upstash Redis REST SET NX dedupe. Fail-open: any error counts as acquired."""

    def __init__(self, url: str, token: str):
        self.base = url.rstrip("/")
        self.token = token

    @classmethod
    def from_env(cls) -> "RedisDedupe | None":
        url = os.environ.get("UPSTASH_REDIS_REST_URL", "")
        token = os.environ.get("UPSTASH_REDIS_REST_TOKEN", "")
        return cls(url, token) if url and token else None

    def try_acquire(self, key: str) -> bool:
        quoted = urllib.parse.quote(key, safe="")
        req = urllib.request.Request(
            f"{self.base}/set/{quoted}/1/NX/EX/{REDIS_TTL_SECONDS}",
            method="POST",
        )
        req.add_header("Authorization", f"Bearer {self.token}")
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                result = json.loads(resp.read().decode())
            return result.get("result") == "OK"
        except Exception as exc:  # fail open; DB unique constraint still dedupes
            print(f"redis dedupe unavailable ({exc}); proceeding via DB constraint", file=sys.stderr)
            return True


def last_status_map(history_path: Path) -> dict[tuple[str, str, str, str], object]:
    last: dict[tuple[str, str, str, str], object] = {}
    if not history_path.exists():
        return last
    for line in history_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue
        if entry.get("field") == "statusCode" and entry.get("l2Id"):
            key = (str(entry.get("category") or ""), str(entry.get("productId")),
                   str(entry.get("priceGroup")), str(entry.get("l2Id")))
            last[key] = entry.get("to")
    return last


def evaluate(rest, payload: dict, history_last: dict, *, redis=None, store_fetcher=None,
             today: str, max_store_fetches: int = MAX_STORE_FETCHES) -> dict:
    watches = rest.fetch("watchlist", "*") or []
    products = {
        (str(p.get("category")), str(p.get("productId")), str(p.get("priceGroup"))): p
        for p in payload.get("products") or []
    }
    previous_store = {}
    if store_fetcher is not None:
        for row in rest.fetch("store_stock_snapshot", "*") or []:
            previous_store[(str(row["l2_id"]), str(row["store_id"]))] = row.get("stock_status")

    alerts: list[dict] = []
    store_rows: list[dict] = []
    store_fetches = 0
    cap_warned = False
    checked_at = datetime.now(timezone.utc).isoformat()

    def maybe_alert(watch: dict, alert_type: str, message: str, alert_payload: dict) -> None:
        key = f"alert:{watch['id']}:{alert_type}:{today}"
        if redis is not None and not redis.try_acquire(key):
            return
        alerts.append({
            "user_id": watch["user_id"],
            "watchlist_id": watch["id"],
            "alert_type": alert_type,
            "event_date": today,
            "message": message,
            "payload": alert_payload,
        })

    for watch in watches:
        pkey = (str(watch["category"]), str(watch["product_id"]), str(watch["price_group"]))
        product = products.get(pkey)
        if product is None:
            continue
        scope = [v for v in product.get("variants") or []
                 if not watch.get("l2_id") or str(v.get("l2Id")) == str(watch["l2_id"])]

        target = watch.get("target_price")
        if target is not None:
            prices = [(v.get("promo") if v.get("promo") is not None else v.get("price"))
                      for v in scope]
            prices = [p for p in prices if p is not None]
            if prices and min(prices) <= float(target):
                current = min(prices)
                maybe_alert(watch, "price_target",
                            f"{product.get('name')} now ${current:.2f} (target ${float(target):.2f})",
                            {"current_price": current, "target_price": float(target),
                             "productId": pkey[1]})

        restocked = [
            v for v in scope
            if v.get("statusCode") == "IN_STOCK"
            and history_last.get((*pkey, str(v.get("l2Id")))) in ("STOCK_OUT", "LOW_STOCK")
        ]
        if restocked:
            maybe_alert(watch, "back_in_stock",
                        f"{product.get('name')} is back in stock ({len(restocked)} variant(s))",
                        {"l2Ids": [str(v.get("l2Id")) for v in restocked]})

        if watch.get("store_alert") and store_fetcher is not None:
            for variant in scope:
                if store_fetches >= max_store_fetches:
                    if not cap_warned:
                        print(f"store fetch cap {max_store_fetches} reached; remaining watches get price/back-in-stock alerts only", file=sys.stderr)
                        cap_warned = True
                    break
                l2_id = str(variant.get("l2Id"))
                rows = store_fetcher(l2_id, pkey[2])
                store_fetches += 1
                gained = []
                for row in rows:
                    store_rows.append({
                        "l2_id": l2_id,
                        "store_id": str(row["storeId"]),
                        "store_name": row.get("storeName"),
                        "stock_status": row.get("stockStatus"),
                        "checked_at": checked_at,
                    })
                    if row.get("stockStatus") == "IN_STOCK" and previous_store.get((l2_id, str(row["storeId"]))) != "IN_STOCK":
                        gained.append(row.get("storeName"))
                if gained:
                    maybe_alert(watch, "store_stock",
                                f"{product.get('name')} in stock at: {', '.join(str(g) for g in gained)}",
                                {"l2Id": l2_id, "stores": gained})

    if alerts:
        rest.upsert("alert_events", alerts, "watchlist_id,alert_type,event_date", ignore_duplicates=True)
    if store_rows:
        rest.upsert("store_stock_snapshot", store_rows, "l2_id,store_id")
    return {"watches": len(watches), "alerts": len(alerts),
            "store_fetches": store_fetches, "store_rows": len(store_rows)}


def default_store_fetcher(data_dir: Path) -> object:
    """Fetch all committed stores; use the limited sample if that file is unavailable."""
    import scrape_uniqlo as sq
    from curl_cffi import requests

    try:
        store_rows = load_json(data_dir / "stores.json")
        keywords = tuple(str(row["name"]) for row in store_rows
                         if isinstance(row, dict) and row.get("name"))
    except (OSError, TypeError, json.JSONDecodeError):
        keywords = ()
    if not keywords:
        # shortcut: five stores, use committed stores.json once the source is restored.
        print("stores.json unavailable or empty; using limited sample stores", file=sys.stderr)
        keywords = sq.SAMPLE_STORE_KEYWORDS
    session = requests.Session(impersonate="chrome")
    return lambda l2_id, price_group: sq.fetch_store_stock(session, l2_id, price_group, keywords)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path(__file__).resolve().parents[1] / "data")
    args = parser.parse_args()
    url = os.environ.get("SUPABASE_URL", "")
    key = os.environ.get("SUPABASE_SECRET_KEY", "")
    if not url or not key:
        print("SUPABASE_URL / SUPABASE_SECRET_KEY not set; skipping watchlist evaluation")
        return 0
    payload = load_json(args.data_dir / "latest.json")
    today = str(payload.get("generated_at") or datetime.now(timezone.utc).date().isoformat())[:10]
    rest = Rest(url, key)
    summary = evaluate(
        rest, payload, last_status_map(args.data_dir / "history.jsonl"),
        redis=RedisDedupe.from_env(),
        store_fetcher=default_store_fetcher(args.data_dir),
        today=today,
    )
    print(json.dumps(summary))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
