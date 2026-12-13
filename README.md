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

## Status / open items

- Online stock + prices: live-probed 2026-12-13 (women 875 / men 776 / kids 220 / baby 138).
- **Per-store pickup stock: endpoint not yet isolated** — PDP has a "Find in store" UI but
  `storeId` is rejected on `l2s`; capture a store selection in a real browser next.
  Research notes live in theprawnresearch `docs/research/04-uniqlo-sg-product-tracker.md`
  (gitignored there; copy manually between machines).

Daily volume is deliberately courtesy-level: serial requests, one pass per day.
