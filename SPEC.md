# Spec: UniQlo SG product tracker

Date: 2026-12-13 · Author: Sisyphus (grill with Bryan) · Status: REVIEW
Full probe evidence: `docs/research/04-uniqlo-sg-product-tracker.md`.

## Problem

UniQlo SG (uniqlo.com/sg/en) has no historical price/stock view: products appear, sell out and
vanish with no record. We want a daily-tracked catalogue of SG products with packshot-only
photos, price history and stock availability, in the same cron-snapshot style as smucourses.

## Goal

A public webapp backed by daily snapshots: every SG listing (women/men/kids/baby) with product
name, current price, a human-free product photo, and per-variant stock status — plus history
so price changes and sell-outs are visible over time.

## Non-Goals

- Checkout, cart, or any write interaction with uniqlo.com.
- Per-store pickup stock until its endpoint is isolated (probe item T4 below; online stock ships first).
- Price alerts/notifications (possible later consumer of the same snapshots).

## Design

- Source: public Commerce API (`/sg/api/commerce/v5/en/products`, header `x-fr-clientid: uq.sg.web-spa`) via `curl_cffi` Chrome impersonation (Akamai TLS gate; plain HTTP clients are blocked). Listing by category `path` (5855 women / 5856 men / 5857 kids / 5858 baby, ~2,009 listings), variants+prices+stocks via `l2s?withPrices=true&withStocks=true`, stores via `map.uniqlo.com` storelocator (30 stores).
- Photo rule (hybrid, locked): keep the first image entry (main, else sub) whose entry has **no `model[]`** — those are packshots. ML person/face detection is the planned backstop over kept images.
- Cadence: daily cron (GitHub Actions `daily_scrape.yml`), serial requests with the API's own pagination; output `data/latest.json` (tracked) + dated `data/snapshots/<date>.json` (gitignored history).
- Viewer: static `web/index.html` over `data/latest.json` (photo, name, price, stock) — deploy target Vercel or Pages like smucourses.

## Invariants

- V1: Every daily run either writes a complete `latest.json` or fails loudly (no partial commits) — `status: ok` checked on every API response.
- V2: Every product photo in `latest.json` comes from an image entry without `model[]`.
- V3: Snapshot dates are monotonic; `latest.json` always equals the newest snapshot.
- V4: Scrape volume stays courtesy-level: serial, one full pass/day, back off on sustained refusals.
- V5: No credentials or session cookies in repo or workflow files (public API only).

## Tasks

- T1: Scraper (listing + l2s + stores, packshot rule, `--max-products` smoke mode) — `scripts/scrape_uniqlo.py` (done; full baseline 2026-12-13: 2,005 products, counts == API listing totals per category, packshot 1996/2005, 32,849 variants, 30 stores)
- T2: Daily cron + tracked data output — `.github/workflows/daily_scrape.yml` (done; baseline committed 2026-12-13 in run 49124341330; PR-pipeline cutover via `data_sync.yml` + branch protection pending owner-set valid `GH_PAT` secret — see `.agents/tickets/2026-12-13-smucourses-maturity-launch/tickets.md`)
- T3: Static web viewer — `web/index.html` (done; deployed 2026-12-13 to Vercel project `uniqlosgproducts` — `uniqlosgproducts.vercel.app` + `uniqlosgproducts.hong-yi.me` both live; phase-2 design/features specced in `.agents/tickets/2026-12-13-smucourses-maturity-launch/tickets.md`)
- T4: Per-store pickup stock endpoint — RESOLVED 2026-12-14: `GET /l2s/{l2Id}/stores?keyword={full store name}&unit=km&priceGroup={pg}` (browser capture on the `/store-inventory` page; replicated via curl_cffi; keyword must be a full store name or HTTP 400; `storeId` is storelocator locationId). Implemented behind `--store-stock-sample N` (flagship stores, default off); full-coverage design is plan ticket T16. Evidence in research doc §7.
- T5: ML face/person backstop over kept packshots (open)

## Verification

| Check | How |
|---|---|
| Scraper smoke | `python scripts/scrape_uniqlo.py --max-products 5` → 20 products, all with packshot URLs |
| Inventory reconciliation | category counts in `latest.json` match listing API `pagination.total` (875/776/220/138 on 2026-12-13) |
| CI | `.github/workflows/ci.yml` compiles scraper and runs `--help` on every PR/push touching Python |
| Cron | Actions run `daily_scrape` commits a fresh `data/latest.json` or fails visibly |

## Risks

- Akamai fingerprint drift breaks curl_cffi access suddenly: symptom is 403/`status:nok` storms — mitigated by V4 backoff and the browser-tier fallback documented in the research doc.
- robots.txt disallows filter/search crawling; we use the public API at daily courtesy volume — accept and monitor.
- Store-stock endpoint may not exist for SG (third-party wrappers serve only US/JP/KR): T4 may conclude "online only" — tracker is designed to ship without it.
- Listing totals count price-group listings, not distinct products: dedupe by (`category`, `productId`, `priceGroup`) — 308 listings exist under both women and men with identical (productId, priceGroup); keying without category silently drops the men copies (measured 2026-12-13, men 468 vs API total 776). The validator asserts counts reconcile with the payload's `listing_totals`.
