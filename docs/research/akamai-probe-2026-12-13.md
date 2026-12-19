# Akamai bare-client probe — 2026-12-13

Ticket T10(a). Question: is TLS impersonation (`curl_cffi`, `impersonate="chrome"`)
load-bearing at volume, or only a nicety? Method: courtesy serial probe against the
public listing API, bare system `python3` `urllib` (no impersonation) vs `curl_cffi`
from `/tmp/uniqlo-venv`.

## Method

- Endpoint: `GET https://www.uniqlo.com/sg/api/commerce/v5/en/products?path=5858&limit=100&offset=N&httpFailure=true` (baby category).
- Bare client: system `python3` `urllib.request`, **only** header `x-fr-clientid: uq.sg.web-spa`, `timeout=30`. No UA/Accept/Referer, no TLS spoofing.
- Sequence: exactly 1 bare baseline request, then up to 20 serial bare listing requests (offsets 0..19) with a 1s delay between them.
- Comparison: up to 5 `curl_cffi` requests (`Session(impersonate="chrome")`, same single header), serial, 1s delay.
- Hard cap ~25 requests total, serial throughout. Abort immediately on 3 consecutive refusals (HTTP 403 or envelope `status:"nok"` or transport timeout) and record the stop.
- Recorded per request: HTTP code, envelope `status`, wall latency.

## Results

### Bare `urllib` (no impersonation)

| # | phase | offset | HTTP | envelope status | latency | outcome |
|---|-------|--------|------|-----------------|---------|---------|
| 1 | single | — | none | none | 30,104 ms | `TimeoutError: read operation timed out` |
| 2 | serial | 0 | none | none | 30,052 ms | `TimeoutError: read operation timed out` |
| 3 | serial | 1 | none | none | 30,048 ms | `TimeoutError: read operation timed out` |

- Requests actually sent: **3** (1 baseline + 2 serial). Planned 20 serial requests were **not** sent: aborted after **3 consecutive refusals** per the courtesy stop rule.
- HTTP codes observed: none (connection established, no response body — blackholed). Envelope `status`: none.
- All 3 requests hung to the full 30s read timeout. No 403 body, no `nok` envelope — Akamai drops the response rather than replying.

### `curl_cffi` (`impersonate="chrome"`, comparison)

| # | offset | HTTP | envelope status | latency |
|---|--------|------|-----------------|---------|
| 1 | 0 | 200 | `ok` | 1,518 ms |
| 2 | 1 | 200 | `ok` | 971 ms |
| 3 | 2 | 200 | `ok` | 854 ms |

- Requests sent: **3** (cap of 5 not reached; no need). All 200 / `ok`, mean latency ~1.1s.
- Total requests across both clients: **6** — well under the ~25 hard cap.

## Conclusion

**Impersonation is load-bearing — and not merely at volume.** The bare client was
blackholed on the *very first* request (30s read timeout, no HTTP response at all),
so the failure is not a rate/volume effect that appears after N requests. A single
bare request cannot complete; 20 serial bare requests are therefore moot. The
`curl_cffi` Chrome impersonation completes the same requests in ~1s with 200/`ok`.

Operational decision: **keep `curl_cffi` unconditionally.** Do not attempt a bare
`urllib`/`httpx` fallback for the daily pass, and do not treat a bare-client success
as evidence that impersonation can be dropped. The fingerprint is the gate from
request #1, exactly as recorded in `04-uniqlo-sg-product-tracker.md` §8.

## Stock-only endpoint note (T10(b) evaluation)

The `/products/{id}/price-groups/{pg}/stock?httpFailure=true` endpoint returns the
same `stocks` dict as `l2s` without variants/prices — a real **payload** saving. It
does **not** reduce **request count**: a stock-only pass still needs one request per
product (plus listing pages), so the ~2,000-request/day volume is unchanged. Adopt
only if a watchlist/stock-only feature is approved; it is not a courtesy-volume win.
