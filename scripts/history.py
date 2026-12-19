#!/usr/bin/env python3
"""History store for the daily UniQlo SG snapshot (ticket T6).

Pure delta computation between two ``data/latest.json`` payloads plus an
idempotent, append-only ``data/history.jsonl`` store. Products are keyed by
(category, productId, priceGroup) — the same listing can appear under both
women and men; variants by l2Id. Only three per-variant fields are
tracked (price, promo, statusCode) plus product_added/product_removed.

Stdlib only and deliberately independent of scrape_uniqlo: that module imports
curl_cffi at module level, but this one must be importable without it.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

FIELDS = ("price", "promo", "statusCode")
_KEY_FIELDS = ("date", "category", "productId", "priceGroup", "l2Id", "field")


def _product_map(payload: dict) -> dict[tuple[str, str, str], dict]:
    return {
        (str(p.get("category") or ""), str(p.get("productId")), str(p.get("priceGroup"))): p
        for p in payload.get("products") or []
    }


def _variant_map(product: dict) -> dict[str, dict]:
    return {str(v.get("l2Id")): v for v in product.get("variants") or []}


def _entry(
    run_date: str,
    key: tuple[str, str, str],
    field: str,
    l2_id: str | None = None,
    old: object = None,
    new: object = None,
) -> dict:
    category, product_id, price_group = key
    entry: dict = {"date": run_date, "category": category,
                   "productId": product_id, "priceGroup": price_group}
    if l2_id is not None:
        entry["l2Id"] = l2_id
    entry["field"] = field
    if field in FIELDS:
        entry["from"] = old
        entry["to"] = new
    return entry


def compute_deltas(previous: dict, current: dict, run_date: str) -> list[dict]:
    """Pure: per-variant field changes and product add/remove between two payloads.

    Variants present in both products are compared field-by-field; a variant
    added to an existing product has no defined entry shape and is skipped.
    """
    prev = _product_map(previous)
    curr = _product_map(current)
    deltas: list[dict] = []
    for key, product in curr.items():
        if key not in prev:
            deltas.append(_entry(run_date, key, "product_added"))
            continue
        before_variants = _variant_map(prev[key])
        for variant in product.get("variants") or []:
            l2_id = str(variant.get("l2Id"))
            before = before_variants.get(l2_id)
            if before is None:
                continue
            for field in FIELDS:
                if before.get(field) != variant.get(field):
                    deltas.append(
                        _entry(run_date, key, field, l2_id, before.get(field), variant.get(field))
                    )
    for key in prev:
        if key not in curr:
            deltas.append(_entry(run_date, key, "product_removed"))
    return deltas


def _key(entry: dict) -> tuple:
    return tuple(entry.get(field) for field in _KEY_FIELDS)


def _sort_key(entry: dict) -> tuple[str, ...]:
    # None (product_added/removed have no l2Id) sorts before any real l2Id.
    return tuple("" if entry.get(f) is None else str(entry[f]) for f in _KEY_FIELDS)


def merge_entries(existing: list[dict], new: list[dict], run_date: str) -> list[dict]:
    """Replace every entry for run_date with ``new``, dedupe by key, sort."""
    kept = [entry for entry in existing if entry.get("date") != run_date]
    by_key: dict[tuple, dict] = {}
    for entry in kept + new:
        by_key[_key(entry)] = entry
    return sorted(by_key.values(), key=_sort_key)


def load_history(path: Path) -> list[dict]:
    """Read the jsonl store; missing file and corrupt lines are tolerated."""
    if not path.exists():
        return []
    entries: list[dict] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            entry = json.loads(line)
        except (json.JSONDecodeError, TypeError):
            continue
        if isinstance(entry, dict):
            entries.append(entry)
    return entries


def _atomic_write_lines(path: Path, entries: list[dict]) -> None:
    # Local 4-line helper: importing scrape_uniqlo.atomic_write_json would pull
    # curl_cffi in at import time, but this module must stay stdlib-only.
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text("".join(json.dumps(e, ensure_ascii=False) + "\n" for e in entries), encoding="utf-8")
    os.replace(tmp, path)


def append_history(path: Path, deltas: list[dict], run_date: str) -> None:
    """Idempotently merge ``deltas`` for run_date into the jsonl store."""
    path.parent.mkdir(parents=True, exist_ok=True)
    _atomic_write_lines(path, merge_entries(load_history(path), deltas, run_date))


def backfill(snapshots: list[tuple[str, dict]], path: Path) -> None:
    """Replay ordered (date, latest.json payload) pairs into the store.

    Left unrun: the full baseline has not landed yet. The caller supplies the
    snapshots (e.g. from ``git log -p -- data/latest.json``) chronologically.
    """
    for (_, previous), (run_date, current) in zip(snapshots, snapshots[1:]):
        append_history(path, compute_deltas(previous, current, run_date), run_date)
