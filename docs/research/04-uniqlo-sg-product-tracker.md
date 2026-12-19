# 04 — UniQlo SG product tracker: site probe, API inventory, scraper design

**Date:** 2026-12-13 · **Type:** deep research (probe) + repo scaffold · **Target:** https://www.uniqlo.com/sg/en/ · **Repo:** `hongyime/uniqlosgproducts` (scaffolded with this doc)

---

## 1. TL;DR

- **The SG store has a clean public JSON Commerce API.** Listing, variants, prices and online stock are all available without a browser, using `curl_cffi` (Chrome TLS impersonation) + header `x-fr-clientid: uq.sg.web-spa`. Plain `curl`/`httpx` get Akamai challenges — TLS fingerprinting is the gate, not just headers.
- **Catalogue size (live, 2026-12-13):** women 875, men 776, kids 220, baby 138 listings (2,009 price-group listings across paths 5855–5858).
- **Photos are typed in the API:** `images.main` is keyed by colour displayCode; entries with a `model[]` array are on-model shots, entries without are packshots. That gives the no-humans filter heuristically, with ML face/person detection as backstop (locked decision: hybrid).
- **Online stock is per-variant** via the `l2s`/`stock` endpoints (`statusCode`, `quantity`, `backInStock`, GST-inclusive `taxPolicy: INCLUSIVE`).
- **Per-store pickup stock is NOT yet isolated.** The PDP has a "Find in store" UI and variants carry `searchInStoresAvailable`, but there is no `storeId` query support on `l2s` (HTTP 400 "Invalid value"), and expanding the store list fired no new commerce-API call in headless probing. Store stock remains the one open probe item (see §7).
- **Browser probing needs stealth Playwright:** stock browse.cjs headless was served `Access Denied` with `navigator.webdriver=true` exposed. With `--disable-blink-features=AutomationControlled` + webdriver masking the PDP loads fine; the homepage still returned Access Denied headlessly. The API path avoids the browser entirely — use the browser only for the store-stock question.

## 2. Locked decisions (grill, 2026-12-13)

| Decision | Picked |
|---|---|
| Scope | SG online store, all categories, **plus store-pickup stock** (probe item) |
| Photo filter | **Hybrid**: site image-role heuristics first (`model[]` typing), ML person/face detection as backstop; drop any image with humans |
| History cadence | **Daily snapshot** (price + stock), smucourses-style cron |
| Deliverable | This doc + `hongyime/uniqlosgproducts` repo scaffold with daily scraper |

## 3. Platform & API inventory (live-confirmed unless marked)

Base: `https://www.uniqlo.com/sg/api/commerce/v5/en` (custom Fast Retailing Commerce API + React SPA; not Salesforce/Adobe). Required header: `x-fr-clientid: uq.sg.web-spa`.

| Purpose | Endpoint | Notes |
|---|---|---|
| Category listing | `GET /products?path={5855\|5856\|5857\|5858}&limit=100&offset=N&httpFailure=true` | **200 OK** via curl_cffi. Envelope `{status:"ok", result:{items, pagination:{total}, aggregations}}`. Refusals can be HTTP 200 with `status:"nok"` — check `status`, not just HTTP code |
| Variants + prices + online stock | `GET /products/{productId}/price-groups/{pg}/l2s?withPrices=true&withStocks=true&includePreviousPrice=false&withMemberPricing=true&httpFailure=true` | PDP's own call. `result.l2s[]` variants (25 on the probed skirt), `result.stocks` dict keyed by `l2Id`, `result.prices` dict keyed by `l2Id` (`guest.base.value`, SGD `$`, **taxPolicy INCLUSIVE**) |
| Online stock only | `GET /products/{id}/price-groups/{pg}/stock?httpFailure=true` | Same `stocks` dict without variants/prices — cheaper for daily stock-only passes |
| Taxonomies | `GET /products/taxonomies?withSubcategories=true&httpFailure=true` | Category tree |
| Store locator | `https://map.uniqlo.com/sg/api/storelocator/v1/en/stores?limit=30&offset=0` | **200 OK**, 30 SG stores. Fields: `id` (8-digit, e.g. ION Orchard `11300002`, Orchard Central `11300028`), `locationId` (different ID space — join on `id`), `clickAndCollectFlag` |
| Product PDP (browser) | `https://www.uniqlo.com/sg/en/products/{productId}/{priceGroup}` | e.g. `/products/E400571-000/00` |

Listing item shape (live): `productId` (`E491292-000`), `priceGroup` (`00`), `name`, `prices.base/promor` (numeric value + `currency{code:SGD, symbol:"$"}`), `colors[]`, `sizes[]`, `images.main/sub/chip`, `storeStockOnly`, `representativeColorDisplayCode`. Price group trap: `00` = regular, `01` = sale colours/sizes; querying stock under the wrong group returns all-OOS.

## 4. Sitemap & discovery

- `robots.txt` lives at `https://www.uniqlo.com/robots.txt` (not under `/sg/en/`). It disallows filter-param URLs (`categoryIds`, `flagCodes`, `inventoryCondition`, `priceRanges`, `sizeCodes`, `storeId`, `follow=no`), `search?q=`, cart — i.e. crawl the API/sitemap, don't crawl filtered HTML.
- SG product sitemap: `https://www.uniqlo.com/sg/en/sitemap_sg-en_products.xml.gz` (via index `sitemap_sg-en_index.xml`), one URL per product × price group, daily `lastmod`. Useful as a delta seed, but the listing API already enumerates everything — prefer the API.

## 5. Images & the no-humans filter

CDN: `https://image.uniqlo.com/UQ/ST3/sg/imagesgoods/{productCode}/item/sggoods_{colorDisplayCode}_{productCode}_3x4.jpg` (SG region segment confirmed live; `chip/` swatches and `sub/` detail shots follow the same pattern).

Typing (live-confirmed): `images.main` is a dict keyed by colour displayCode; each entry is `{image, model?: [{modelGender}]}`. **Presence of `model[]` = on-model photo; absence = packshot.** Caveat found in the scaffold proof run: many products (especially womens) have **only on-model heroes in `main`** — their packshots are the `images.sub[]` entries without `model` (sub0 is typically on-model, later subs are packshots/details). Filter rule (as implemented): first `main` entry without `model[]`, else first `sub` entry without `model[]`; ML person/face detection remains the planned backstop over kept images. Deterministic from API data for the large majority — no need to vision-scan the whole catalogue.

## 6. Stock & price model

- Per-variant (colour × size × length, `l2Id` 8 digits, SKU-shaped `communicationCode` like `406505-05-058-000`): `stocks[l2Id] = {statusCode: IN_STOCK|LOW_STOCK|STOCK_OUT, quantity (capped ~11), transitStatus, backInStock, isDCStock, statusLocalized}`.
- Prices per variant in `l2s` response: `prices[l2Id].guest.base.value` SGD, GST-inclusive; `promo` when on sale; `isDualPrice` flag.
- History: daily cron snapshot of (product, variant, price, promo, statusCode, quantity, backInStock) gives full price/stock history. ~2,009 listings × (1 listing call/100 + 1 l2s call/product) ≈ 2,030 requests/day — serial with jitter, business-hours spread.

## 7. Store-pickup stock — open item

Evidence gathered:
- PDP renders "Find in store / Select a store / Nearby stores with available stock" and variants carry `searchInStoresAvailable: true`.
- `l2s?...&storeId=11300002` → HTTP 400 `Invalid value` (param `storeId` rejected there).
- In stealth-browser probing, expanding "SHOW ALL" stores fired **no** new `/api/commerce/` request — availability data appears embedded in initial payloads or served from the storelocator host (`map.uniqlo.com`) on selection.
- Third-party API wrappers (Scavio etc.) serve store-stock only for US/JP/KR — SG unconfirmed there too.
- UniQlo SG FAQ distinguishes app "Store Inventory Status" (salesfloor stock) from Click & Collect (warehouse-dispatched) — do not conflate with online `isDCStock`.

Next probe (needs an interactive browser session): select a specific store in the PDP picker and capture the resulting request host/path; `/stock` with candidate params is the first thing to try once that capture exists. Until then the tracker ships online stock + the 30-store locator list, with store stock behind a feature flag in the scraper.

**Resolution (2026-12-14, stealth-browser capture + curl_cffi replication): the endpoint EXISTS.**

- PDP → "Find in store" navigates to `/sg/en/products/{id}/{pg}/store-inventory?colorDisplayCode=..&sizeDisplayCode=..`; searching a store name ("ION Orchard") fires exactly one stock call (the nearby-stores accordion on the PDP fires none — it filters already-loaded data and showed "No store matches" without geolocation):
  `GET https://www.uniqlo.com/sg/api/commerce/v5/en/l2s/{l2Id}/stores?keyword={full store name}&unit=km&priceGroup={pg}&limit=5&httpFailure=true`
- `{l2Id}` is the *variant* id (colour×size SKU, e.g. `09797327` = E491292-000 colour 09 size 004 — the PDP's selected variant). Response: `{pagination:{total,count,offset}, stores:[{storeId, g1ImsStoreId6, storeName, distance, orderAndPickFlag, businessStatus, kidsFlag/babyFlag/maternityFlag/menFlag/womenFlag, stockStatus}]}`. `stockStatus` ∈ `IN_STOCK|LOW_STOCK|STOCK_OUT` (observed LOW_STOCK at ION Orchard, IN_STOCK at Tampines Mall for the same variant).
- `keyword` is **required and must be a full store name**: absent, single-char (`a`), and substring (`Orchard`) keywords all return HTTP 400; full names (`ION Orchard`, `Tampines Mall`) return 200. `storeId` is in storelocator **locationId** space (ION Orchard `101518`, Tampines Mall `121308`) — join `data/stores.json` on `locationId`, not on the 8-digit storelocator `id`.
- Works with plain `curl_cffi` + `x-fr-clientid` session (no browser needed): replicated both responses outside the browser.
- Volume math: one call per (variant × store-name). Unique l2Ids across the catalogue are ~26k (women/men copies share l2Ids), so full 30-store coverage is ~26k calls/day-equivalent even before the ×30 store dimension — a sampled/rotating or watchlist-driven design is required (plan ticket T16). Implemented `fetch_store_stock()` + `--store-stock-sample N` (first N products/category × 5 flagship store names, l2Id cache shared across women/men copies, default OFF); viewer detail renders sampled per-store rows when present.

## 8. Anti-bot posture

- Akamai Bot Manager (`_abck`, `bm_sz`) + TLS/JA3 fingerprinting: `httpx`/plain curl are blocked on the API regardless of UA; **`curl_cffi` with Chrome impersonation works** (confirmed live for listing, l2s, stock, storelocator). RSSHub's UniQlo route similarly uses plain requests + client-id header.
- No published rate limit. Courtesy design: serial requests, jitter, one full pass per day, stop on sustained 403/`status:nok`, never parallel-burst listings.
- Browser tier (only if store-stock capture needs it): Playwright with automation-banner suppression (`--disable-blink-features=AutomationControlled`, webdriver undefined, SG locale/timezone). Headless homepage was still denied; PDPs load. Keep browser use minimal and manual.

## 9. Scraper design (scaffolded in hongyime/uniqlosgproducts)

- `scripts/scrape_uniqlo.py` (curl_cffi): paginate 4 category paths → per product pick packshot image (no `model[]`) → `l2s` for variants/prices/stocks → merge with `stores.json` → write `data/latest.json` (tracked) + dated snapshot (gitignored). `--max-products N` dry-run mode.
- `.github/workflows/daily_scrape.yml`: daily cron, installs curl_cffi, runs scraper, commits `data/latest.json`.
- `web/index.html`: static viewer over `data/latest.json` (photo, name, price, stock status) — placeholder frontend, Vercel/Pages-deployable like smucourses.

## 10. Risks

- robots.txt disallows filter/search crawling; API use is a grey area — keep volume courtesy-level (daily, serial) and be ready to stop.
- Akamai rules change without notice; the curl_cffi fingerprint is the fragile part. Symptom = sudden 403/`nok` storm → back off, don't rotate aggressively.
- Listing `total` counts price-group listings, not distinct products (same product appears under `00`/`01`); dedupe by `productId` and keep all price groups.
- Sale detection on SG is limited (no reliable discount % from API in OSS trackers); rely on `promo` price + `flagCodes=discount` listing pass if needed.
