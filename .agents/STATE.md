# STATE

## Current (2026-12-14)

Live system: daily GitHub-hosted scrape → validated `data/latest.json` +
`history.jsonl` on `main` → Vercel static viewer (both domains) → Supabase
mirror sync. Full history of this file archived in
`.agents/handoffs/2026-12-13-state-archive.md`; decisions in `JOURNAL.md`;
ticket plan in `.agents/tickets/2026-12-13-smucourses-maturity-launch/tickets.md`.

- **Catalogue:** 2,005 products (women 872 / men 776 / kids 219 / baby 138),
  counts reconcile with API `listing_totals` (validator-enforced), packshot
  1996/2005, 32,849 variants. Catalogue identity = (category, productId,
  priceGroup) — 308 listings exist under both women and men.
- **Scraper:** checkpoint/resume, atomic idempotent writes, retry+backoff,
  fingerprint-consistent headers (no manual UA), `curl-cffi==0.17.1` pinned,
  0.7s+jitter serial. Bot rebases before push. Colour names merged from
  listing `colors[]` (22=ORANGE); chip fallback for chip-only listings (9).
- **Viewer:** phase-2 static app (search, sort, category chips, in-stock
  filter, detail dialog with variant matrix, sampled per-store rows, stores
  list), CAPS names, cm sizes for kids/baby, `In stock (N online)` wording.
- **Supabase LIVE:** schema applied (aws-1-ap-northeast-2 pooler), first sync
  verified (2005/32849/30/431), daily sync step in `daily_scrape.yml`.
  Publishable anon read via RLS; secret key only in Actions secrets.
- **Store-stock (T8) RESOLVED:** `GET /l2s/{l2Id}/stores?keyword={full store
  name}` — see research doc §7. Implemented `--store-stock-sample N` (default
  off, flagship stores). Full coverage design = ticket T16.
- **Tests:** 62 unit tests (scraper/history/validator/checked-merge/heartbeat/
  face-backstop), CI runs unit + committed-data validation + live smoke (5/cat).

## Update 2026-12-14 — accounts/alerts/store-stock (T16–T19)

- T16: per-store fetch path proven at full breadth (one variant × all 30 store
  names via fetch_store_stock); watchlist-driven store checks live in
  eval_watchlist.py (cap 2000 fetches/run) writing store_stock_snapshot;
  NG_STORE stockStatus (observed 1/30 stores) labelled "not carried" in viewer.
  Catalogue-wide bulk per-store remains sample-flag only (volume math in §7).
- T17: Supabase Auth magic-link in the viewer (publishable key client-side,
  RLS owner-only watchlist/alert_events); detail dialog gains Watch button +
  optional target price + store-alert toggle; watchlist panel with alerts.
- T18: eval_watchlist.py runs daily after sync — price-target, back-in-stock
  (vs history.jsonl), and store-stock transition alerts; DB-unique dedupe +
  optional Redis NX. Email delivery NOT wired (no provider creds yet).
- T19: Redis env contract only (UPSTASH_REDIS_REST_URL/TOKEN unset → fail-open
  DB dedupe). Migration 20261214_accounts_alerts.sql applied + RLS verified
  (anon reads zero watchlist rows).

## Next / blocked

1. Colour/chip rescrape LANDED (run 49184264849): 2,061 products, photos
   2061/2061 (chip fallback), colorName on 92.4% of variants (global
   accumulation shipped after; next run completes coverage).
2. **T5 cutover executing:** valid `GH_PAT` confirmed in Actions secrets
   (2026-12-14). Restoring `data_sync.yml` cron + Supabase sync step there,
   retiring direct-push `daily_scrape.yml`, then branch protection
   (Build+Vercel) after the first checked-merge cycle proves out.
   Cutover committed 2026-12-14: cron restored, Supabase sync step added to
   data_sync, direct-push daily_scrape retired; first full PR cycle dispatched.
   Cycle 1 PR #8 created via GH_PAT (rebase guard worked); gate gaps found+fixed:
   CI paths lacked data/** (no Build check on data PRs), catalogue fetch hit the
   Contents API 1MB cap (now raw media type), dependency-review fails repo-wide
   (dependency graph disabled; paths-filtered to manifest PRs, owner toggle pending).
   Cycle 1 (run 49295587216): scrape+validate perfect (2,051 @100% photos) but
   Cycle 2 created PR #8 via GH_PAT; gate gaps fixed (CI data paths, raw fetch,
   dep-review paths, smoke totals waiver `--skip-totals` — full runs stay strict).
   branch push rejected — commit based on pre-cutover main would reintroduce
   the deleted workflow file (App token lacks workflows scope). Fix: bot
   rebases onto origin main before branch push (same guard as daily scrape).
3. Rotate pasted secrets (Supabase secret key + DB password; GH classic token
   already invalid). Update Actions secrets via UI after rotation.
4. Specced future: T16 per-store full coverage + map, T17 accounts
   (Supabase Auth), T18 alerts, T19 Redis env (dormant until values set).
5. ML backstop stays heuristic-only (Haar evaluated & rejected, see
   `docs/research/ml-backstop-eval.md`).

## Update 2026-12-14 late — T5 complete, mirror exact

- Branch protection LIVE on main: required `Build` + `Vercel`, admins enforced.
- PR #8 bootstrap-merged manually (stale dep-review failure predated its path
  fix); cycle 3 (run 49330427018) then ran fully automatically: scrape → PR #9
  via GH_PAT → Build+Vercel green → checked-bot-merge merged it (17:17Z).
  Direct-push workflow retired; `data_sync.yml` cron (03:17Z) is the only
  scheduled path. No human pushes to main while a cycle is in flight.
- Supabase mirror now byte-exact vs git after snapshot_at ghost sweeps on
  products+variants and replace-day history sync (2047/33638/30/459 verified
  via anon counts). Colour/chip rescrape landed: 2,061 products at 100% photos
  (catalogue drifts daily; validator reconciles per-run totals).
- Remaining owner toggles: dependency graph ON (restores dep-review on manifest
  PRs), rotate chat-pasted secrets, then set fresh values via UI.

Enable hooks per clone: `git config core.hooksPath githooks` (hooks are
executable in-repo since 2026-12-14; pre-commit enforces this file ≤12 KB).

## Update 2026-12-14 — full sweep + Supabase slim (owner decisions)

- Owner chose: **full sharded per-store sweep**, **identity-only Supabase**,
  **no email** (in-app alerts only). Executing both:
- Sweep: `store_stock_sweep.yml` 120 matrix shards (30 stores × 4 categories,
  serial per shard, ~2–3 h wall) → merge job → `data/store-stock.json`
  (compact 1-char-per-store encoding, ~1–2 MB) → `data-sync/store-stock-<date>`
  PR → checked merge (allowlist extended). Viewer lazy-loads it in detail dialog.
- Slim: catalogue mirror tables dropped (migration 20261215, applied post-merge),
  daily mirror sync step removed, `sync_supabase.py` retired (eval_watchlist
  owns its REST client). Supabase now holds only watchlist/alert_events/
  store_stock_snapshot. Git remains the sole catalogue source of truth.
- Correction (2026-12-15): the 120-job category×store sweep was cancelled at
  ~100 min with zero completions (women alone = 17,069 unique l2Ids ≈ 5–8 h/job
  > 350 min cap). Redesigned chunked: global unique l2Ids (27,640) in 7 chunks
  of 4,000 × 30   stores = 210 jobs (~90 min each, ~15 h wall at 20-way
  concurrency); merge runs always() and refuses <50% coverage.
- Chunked sweep dispatched 2026-12-15T06:34Z (run 49480321915): first shards
  completed clean at ~112 min/job (4000 rows, complete metas verified);
  full completion ETA ~18 h wall → merge job auto-PRs data/store-stock.json
  through checked merge. Daily 05:23Z cron queues behind it (concurrency
  group), so sweeps roll continuously once landed. CI PR paths now include
  `.agents/**` so docs PRs get the required Build check (this PR bootstrap
  admin-merged once, see JOURNAL).
- Sweep LANDED 2026-12-16: 210/210 shards, 0 failed (~830k store checks);
  PR #17 data merged (coverage_fraction 1.0, 27,640 l2Ids × 30 stores,
  I 127,883 / L 57,915 / N 643,370 / unknown 32). Viewer lazy-loads
  store-stock.json in the detail dialog. Next scheduled sweep queued behind
  concurrency group picks up NG-skip + trimmed delay code (merged pre-start).
- Sweep optimisation (owner-directed 2026-12-16): store-endpoint delay trimmed
  0.7s→0.2s in shard jobs only (latency-bound ~0.6s; retries still absorb
  refusals); NG_STORE pairs (71.8% of sampled rows) skipped on non-Monday
  sweeps using previous store-stock.json, full NG recheck on Mondays.
  Expected daily wall ~21h → ~3h; queued scheduled run picks this up on start.
  (PR #16 test import fix landed with the optimisation.)

## Update 2026-12-16 — Upstash Redis activated

- UPSTASH_REDIS_REST_URL/TOKEN set as Actions secrets (REST verified live:
  PING→PONG, SET/GET round-trip). eval_watchlist's Redis NX dedupe goes active
  on the next data_sync run; DB unique constraint remains the fallback.
  Token was chat-pasted → rotate in the Upstash console and re-set the secret
  when convenient.

## Update 2026-12-16 — viewer visual revamp (shipped)

- Implemented approved Option C in `web/index.html` and `DESIGN.md`: original
  dark tracker-first presentation, responsive masthead/shelf/results/grid,
  explicit catalogue/store-stock/auth/watchlist loading-empty-error-retry and
  pending states, labelled email input, polite live announcements, and
  150–200ms/reduced-motion-safe feedback. Data/Supabase routes are unchanged.
- Verified statically (script parse, IDs/ARIA/state hooks, JSON compatibility,
  contrast ≥4.5:1 for text) and in a real browser (desktop 1280px + mobile
  390px, no overflow, empty/error/retry states, detail dialog + store stock,
  0 console errors). Production deployed via Vercel CLI; PR #19 is queued to
  merge on main once the 210-shard store sweep frees Actions runners.

## Update 2026-12-17 — labeler workflow fixed

- Pull Request Labeler startup_failure root cause: GitHub blocks
  `pull_request_target` on public repos by default since 2026-12-02 without an
  admin Actions event policy. Switched `.github/workflows/labeler.yml` to the
  `pull_request` trigger (in-repo PRs get a write token; fork PRs are not
  labelled - noted in the workflow comment). Verified by the labeler run on the
  fixing PR.

## Update 2026-12-18 — daily watchlist evaluator repaired

- Scheduled Daily Data Sync run 50025012016 completed scrape, validation, and
  PR creation but alert evaluation failed after the identity-only migration
  removed Supabase `stores`. `eval_watchlist.py` now reads committed
  `data/stores.json` names, with the documented five-store fallback if absent,
  malformed, or empty. Scheduled Daily Data Sync run 50267995985 completed
  successfully on 2026-12-18, confirming alert evaluation.

## Update 2026-12-19 — approved light retail viewer redesign

- `web/index.html` and `DESIGN.md` now use an original light, mobile-first
  catalogue layout. Detail selects source-labelled colour then size before
  showing that variant's online status and honest, sortable per-store status
  list; an optional collapsed Leaflet/OpenStreetMap map uses the same stores.
  Freshness is formatted in Asia/Singapore without seconds; no colour hex or
  adult numeric-size inference was added. Leaflet 1.9.4 assets are SRI-pinned.
- Verified: inline JS parse, `git diff --check`, 76/76 tests in an isolated
  temporary venv, committed-data validation, desktop 1280px/mobile 390px with
  no overflow or console errors, dialog focus restoration, map attribution,
  temporary-artifact cleanup, and lead Ponytail re-vet PASS. PR #28 is merged
  and production verified.

## Update 2026-12-19 — availability status refinement

- Added an accessible selected-variant status bar and matching map legend and
  lettered shape markers; verified locally at desktop and 390px. PR #30
  merged; production verification pending.

## Update 2026-12-19 — current handover

- CI workflow-path filter fix is ready for protected merge. Daily Data Sync
  run 50448266719 is in progress; outcome not yet known.
