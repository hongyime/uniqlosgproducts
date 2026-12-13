# uniqlosgproducts

Daily tracker for the UniQlo Singapore online store (`uniqlo.com/sg/en`): full catalogue
(women/men/kids/baby), per-variant price and online stock, snapped once a day by cron.
Photos are **packshots only** — product images with no humans/models (see Photo rule).

## How it works

- `scripts/scrape_uniqlo.py` (Python + `curl_cffi`, Chrome TLS impersonation — the store's
  Akamai gate fingerprints plain HTTP clients) calls the public Commerce API:
  - Listing: `GET /sg/api/commerce/v5/en/products?path={5855..5858}&limit=100&offset=N`
  - Variants/prices/stock: `GET .../products/{id}/price-groups/{pg}/l2s?withPrices=true&withStocks=true`
  - Stores: `GET map.uniqlo.com/sg/api/storelocator/v1/en/stores?limit=30`
- Output: `data/latest.json` (tracked, updated daily by GitHub Actions) +
  `data/snapshots/<date>.json` (local history, gitignored) + `data/stores.json`.
- `web/index.html` is a minimal static viewer over `data/latest.json` (product photo,
  name, price, stock status). Serve the repo root statically to use it.

## Photo rule

`images.main`/`images.sub` entries with a `model[]` array are on-model shots; entries
without are packshots. Many products have only on-model heroes in `main` — their packshots
are model-free `sub` entries. The scraper keeps the first packshot (main first, then sub).
An ML person/face-detection backstop is planned (see research doc) but not yet wired.

## Run locally

```bash
pip install -r requirements.txt
python scripts/scrape_uniqlo.py                 # full pass (~2,000 listings + variants)
python scripts/scrape_uniqlo.py --max-products 5  # smoke run, 5 per category
```

## Runbook (Akamai/fork drift)

The store's Akamai Bot Manager fingerprints TLS clients. The scraper uses
`curl_cffi` with `impersonate="chrome"` and **only** the `x-fr-clientid` header —
the fingerprint owns UA/Accept/Referer. A bare `urllib`/`httpx` client is blackholed
from the first request (see `docs/research/akamai-probe-2026-12-13.md`). Never drop
impersonation, and never add manual browser headers.

**Refusal signals.** A refusal is either HTTP `403`, an HTTP 200 envelope with
`status:"nok"`, or a transport failure/timeout (no response body). Check the
envelope `status`, not just the HTTP code. The scraper retries transient refusals
(transport errors, 429/5xx, `nok`) up to 4 attempts with full-jitter backoff capped
at 60s, treating `Retry-After` as a floor.

**Abort behaviour.** Three consecutive refusals abort the run loudly. The validate
gate then blocks the commit, and a checkpoint-only commit preserves progress — an
invalid `latest.json` is never committed. Do not "push through" a refusal storm.

**Checkpoint resume.** A full (non-smoke) run appends each finished product to
`data/checkpoint-<YYYY-MM-DD>.jsonl`. On the next same-day run the scraper loads it
and prints `resuming: N products already checkpointed`, skipping finished products.
To resume after a failure, simply rerun the same command the next time — the
checkpoint is same-date only; a new day starts a fresh checkpoint. Smoke runs
(`--max-products`) never read or write checkpoints. If you must force a clean
restart, delete that day's checkpoint file first (this discards its progress).

**Fingerprint drift.** Symptom: a sudden 403/`nok` storm where the daily pass used
to succeed. Response: the pin holds — **do not rotate IPs, proxies, or
fingerprints**, and do not solve CAPTCHAs/sensors. Back off, wait a day, and if it
persists escalate to the browser-tier capture path in
`docs/research/04-uniqlo-sg-product-tracker.md` (§8/§10). Aggressive rotation makes
the fingerprint less consistent and worsens scoring.

**`curl-cffi` upgrade procedure.** Dependabot opens a monthly pip bump PR → CI unit
tests must pass → maintainer runs a smoke pass (`python scripts/scrape_uniqlo.py
--max-products 5`) → merge. The fingerprint is fragile; never auto-merge a
`curl-cffi` bump without the smoke test.

**Stock-only endpoint.** `/products/{id}/price-groups/{pg}/stock?httpFailure=true`
returns the same `stocks` dict as `l2s` without variants/prices — a payload saving,
but **no request-count saving** (still one request per product). Adopt only if a
watchlist/stock-only feature is approved; it is not a courtesy-volume win.

## Status / open items

**Live:** https://uniqlosgproducts.hong-yi.me · https://uniqlosgproducts.vercel.app
(Vercel project `uniqlosgproducts`, auto-deploys from `main`. Data also mirrored to
Supabase Postgres when `SUPABASE_URL`/`SUPABASE_SECRET_KEY` secrets are set — see
`supabase/migrations/` and `scripts/sync_supabase.py`.)

- Online stock + prices: live-probed 2026-12-13 (women 875 / men 776 / kids 220 / baby 138).
- **Per-store pickup stock: endpoint not yet isolated** — PDP has a "Find in store" UI but
  `storeId` is rejected on `l2s`; capture a store selection in a real browser next.
  Full probe notes: `docs/research/04-uniqlo-sg-product-tracker.md` in this repo;
  product spec: `SPEC.md`.

Daily volume is deliberately courtesy-level: serial requests, one pass per day.
