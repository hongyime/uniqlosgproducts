# STATE

## 2026-12-13 - scaffold created
- Repo `hongyime/uniqlosgproducts` created (MIT) with daily UniQlo SG tracker scaffold:
  `scripts/scrape_uniqlo.py` (curl_cffi; listing paths 5855–5858 + l2s variants/prices/stocks
  + storelocator), `data/latest.json` tracked output, GitHub Actions daily cron,
  `web/index.html` static viewer.
- Live-probed 2026-12-13: women 875 / men 776 / kids 220 / baby 138 listings; packshot =
  `images.main` entries without `model[]`; stocks keyed by `l2Id`, GST-inclusive prices.
  Full notes: theprawnresearch `docs/research/04-uniqlo-sg-product-tracker.md` (gitignored there).
- Open: per-store pickup stock endpoint unconfirmed (`storeId` rejected on `l2s`; PDP
  "Find in store" data source not isolated). ML face-detection backstop not yet wired.
- Next: first full daily pass in Actions; deploy `web/`; capture store-stock request via
  interactive browser session.

## 2026-12-13 - template alignment + spec
- Aligned to hongyime/theprawntemplate: AGENTS.md, SECURITY.md, STANDARDS.md, CONTRIBUTING.md,
  NOTICE, .gitattributes, githooks, .agents/STATE.template.md, dependabot/labeler/issue
  templates, security workflows (codeql/bandit/semgrep/dependency-review/trufflehog/
  greetings/labeler/lfs-guard/scorecard/summary/auto-merge-bots), Apache-2.0 LICENSE
  (replaces initial MIT). Python CI at .github/workflows/ci.yml (template ci.yml is JS-only).
- Added SPEC.md (product spec) and docs/research/04-uniqlo-sg-product-tracker.md
  (full probe notes) in-repo for takeover agents.
- Enable hooks per clone: `git config core.hooksPath githooks`.

## 2026-12-13 - scraper hardening + tests (baseline prep)
- `scripts/scrape_uniqlo.py`: checkpoint/resume (`data/checkpoint-<date>.jsonl`,
  same-date only, corrupt-tail tolerant), atomic writes, sorted deterministic
  output (idempotent reruns proven byte-identical except `generated_at`),
  retry with backoff+jitter on HTTP/`status:nok` refusals, listing totals
  re-read per page + printed for reconciliation (`listing_totals` vs kept counts).
- `scripts/validate_latest.py`: data-contract gate (counts reconcile, no dup
  keys, packshot coverage >=0.90, empty-variant rate <=0.05). Wired into
  daily_scrape (pre-commit) + CI. Checkpoint-only commit on failure via
  `if: failure()` step; invalid `latest.json` never commits.
- `scripts/tests/test_scrape_uniqlo.py`: 12 stdlib tests (packshot, dedupe,
  pagination, retry, checkpoint, atomic write) — all pass locally; CI runs
  them + validate on committed data. Workflows bumped checkout/setup-python
  v7 (supersedes dependabot PRs #4/#6 content), job timeout 180m, concurrency
  guard, GitHub-hosted runners ONLY (no self-hosted — owner decision).
- Decisions locked with owner 2026-12-13: daily cadence stays; smucourses-level
  maturity = PR data-sync pipeline + branch protection + checked merge +
  tests (specced plan for owner review next); NO credentials shared for T4 —
  interactive browser session / self-captured HAR only (SPEC V5).
- Next: dispatch first FULL baseline in Actions (committed latest.json is
  still the 20-product smoke file); Vercel project `uniqlosgproducts` +
  domains `uniqlosgproducts.vercel.app` / `uniqlosgproducts.hong-yi.me`
  (DNS CNAME already points at Vercel; cert issues once project claims it).

## 2026-12-13 - Akamai fingerprint fix (from research)
- Removed manual UA/Accept/Referer headers: `impersonate="chrome"` owns a
  self-consistent fingerprint+header set (currently macOS Chrome 154 profile);
  hardcoded Windows Chrome/140 UA was a browser-version mismatch Akamai scores.
  HEADERS now only `x-fr-clientid`. Pinned `curl-cffi==0.17.1` (was unpinned).
- Delay raised 0.15s -> 0.7s+jitter; backoff now full-jitter capped 60s with
  `Retry-After` as floor. First baseline dispatch (49074276966, old headers)
  cancelled before redispatch; its checkpoint design made cancel lossless.
- Next: viewer UniQlo-theory redesign + Vercel deploy, then redispatch baseline.

## 2026-12-13 - Vercel deployed + viewer phase 1
- Vercel project `uniqlosgproducts` created (prj_ct3jmiR67gmLSuZroDSziCJNcBy6,
  theprawnvercel), Git-connected to hongyime/uniqlosgproducts (pushes auto-deploy),
  production branch main, root = repo root + `vercel.json` rewrite `/` -> `/web/index.html`.
- Domain `uniqlosgproducts.hong-yi.me` attached + verified against existing CNAME;
  cert issued (expires 2027-03-13). Both `https://uniqlosgproducts.vercel.app` and
  `https://uniqlosgproducts.hong-yi.me` HTTP 200 (smoke data until baseline lands).
- Viewer phase 1 (UniQlo design-theory principles, original code, no brand assets):
  white canvas, rationed red signal only for sale prices, price-forward tabular
  type, hard corners, 2/3/4-up grid, category chips + in-stock filter, sticky
  white header, reduced-motion support. Phase 2 (DESIGN.md, search/detail/history)
  is ticket T8 in the maturity plan.
- Next: redispatch FULL baseline in Actions; write specced ticket plan for owner review.

## 2026-12-13 - baseline dispatched + maturity plan specced
- Full baseline redispatched on fixed headers: Actions run 49074595383
  (workflow_dispatch, GitHub-hosted). Background watcher assigned to reconcile
  kept counts vs that run's `listing_totals`, file size, packshot coverage and
  validate exit when it completes (est. 30-90 min at 0.7s+jitter).
- Specced plan for owner review: `.agents/tickets/2026-12-13-smucourses-maturity-launch/tickets.md`
  — tickets T1 (baseline reconciliation/tuning) through T12 (closeout), B-pipeline
  (data-sync PR + checked merge + branch protection LAST at cutover) as default,
  A-collapse preserved as review decision D1. Owner actions O1-O4 listed there
  (O2 = owner-created GH_PAT secret for PR-triggered checks; never shared in chat).
- Open (owner actions): O1 approve plan, O2 GH_PAT secret (T2+), O3 T4 browser slot,
  O4 confirm Vercel check context name (T5).

## 2026-12-13 - plan approved, full-send execution started
- Owner approved plan fully; T8 (per-store capture) deferred last/excluded.
- ⚠️ Owner-pasted classic PAT was invalid (`Bad credentials`) — stored value
  removed from Actions secrets; `GH_PAT` must be replaced by owner via GitHub
  UI with a valid fine-grained PAT (Contents+PRs write, this repo only).
  Until then PR creation falls back to GITHUB_TOKEN (PRs created but their
  Actions checks may not trigger — dry-run will confirm).
- T2–T4 built: `data_sync.yml` (smoke input, checkpoint restore/preserve),
  `checked-bot-merge.py` (smu port + MIN_PRODUCTS=500 refusal guard),
  `auto-merge-data-sync.yml`, CI job renamed `Build`. 27 unit tests pass.
- Lanes running: T6 history, T9 webapp phase 2, T10/T11 ops+heartbeat, T7 ML eval.
- Next: smoke dry-run dispatch -> observe PR check names -> dry-decision ->
  retire direct-push daily_scrape -> enable branch protection (Build+Vercel).

## 2026-12-13 - lane integration + baseline failure diagnosis
- Baseline run 49074595383 and smoke 49075409359 both FAILED on workflow git
  mechanics, not scraping: full pass completed (~59 min) and validate passed,
  then `git add … data/checkpoint-*.jsonl` died `pathspec did not match`
  (checkpoint deleted on success). Smoke branch pushed OK but PR creation
  refused: repo Actions-PR setting off AND org disables workflow write
  permissions (409) — GITHUB_TOKEN can never create PRs here; GH_PAT mandatory.
- Fixes: `git add -A data/` in daily_scrape + data_sync; data_sync schedule
  disabled until valid GH_PAT (legacy daily_scrape remains scheduled path);
  orphan smoke branch deleted. Branch protection NOT enabled (blocked on O2).
- Lanes integrated (52 tests green): T6 history.py+hook, T9 DESIGN.md+viewer
  phase 2 (JS syntax checked), T10 probe (bare urllib blackholed req #1;
  curl_cffi load-bearing) + README runbook + dependabot pip, T11 heartbeat
  port + vercel.json exception, T7 face_backstop (eval run by lead).
- Next: redispatch full baseline via fixed daily_scrape; T1 reconcile on
  completion; owner sets valid GH_PAT -> restore data_sync cron + T5 cutover.

## 2026-12-13 - T1 first baseline + cross-category dedupe bug
- Run 49082793764 SUCCESS (58m): 1,699 products, latest.json 5.6 MB, history
  1,679 entries, packshot 1692/1699 (0.9959), 0 empty variants, 27,004 SKUs.
  BUT men 468 vs listing_total 776 — reconciliation caught 308 lost listings:
  women∩men share 308 (productId, priceGroup) keys and the global dedupe key
  dropped the men copies. Same deficit in the earlier failed-commit run.
- Fix: catalogue key is now (category, productId, priceGroup) in scraper loop,
  checkpoint load, validate dup-check, and history deltas (entries carry
  category). Payload now stores listing_totals; validator asserts counts
  reconcile with them. Packshot floor tuned 0.90 -> 0.98 (baseline 0.9959).
  Regression tests added (checkpoint cross-category, history cross-category,
  validator totals + duplicate semantics). 58 tests total.
- Next: rerun full baseline on fixed scraper; T1 numbers final on that run.
  Live site still serves the 1,699-product (men-truncated) snapshot until then.

## 2026-12-13 - T1 baseline FINAL + closeout (T12)
- Run 49124341330 SUCCESS (68m41s): 2,005 products — women 872, men 776, kids 219,
  baby 138 — counts == listing_totals every category (validator-enforced now),
  packshot 1996/2005 (99.55%), 32,849 variants, latest.json 6.8 MB, history
  431 entries today (308 product_added = recovered men, 121 statusCode, 2 removed).
  Bot commit 8018f1e on main; both live domains serve the full snapshot.
- Supabase mirror SET UP (owner-supplied project): keys verified valid via REST
  (404 = auth OK, tables absent). Schema at supabase/migrations/20261213_*.sql,
  sync script scripts/sync_supabase.py (stdlib REST upserts), GH Actions secrets
  SUPABASE_URL + SUPABASE_SECRET_KEY set, daily_scrape gained guarded sync step
  (continue-on-error until first verified sync). NOT yet applied: direct PG host
  is IPv6-only from here and no tested pooler region hosts the tenant — owner
  must run the migration SQL once in the Supabase dashboard SQL editor, then the
  next daily run (or a manual sync_supabase.py run by lead) backfills. Frontend
  unchanged: still serves static JSON (images remain UniQlo CDN hotlinks).
- Remaining blocked on owner: valid GH_PAT (PR pipeline cutover T5 + protection),
  Supabase migration paste (sync backfill), rotate pasted GH/Supabase secrets.
- T8 (per-store stock) deferred last per owner directive; everything else in plan done.

## 2026-12-13 - round 2: display correctness + alerts/accounts spec
- Diagnostics: colour names live in listing `colors[]` (22=ORANGE, 67=BLUE),
  l2s has codes only; 9 photo-null listings are chip-only (human-free fallback
  exists); live audit 0 broken hotlinks. Viewer detail lookup also keyed by
  productId alone (wrong-department bug for shared listings) — fixed composite.
- Shipped in code (pending next scrape for data): colorName merge in scraper,
  chip fallback in packshot(), viewer caps names, `Orange (22)` labels, kids/
  baby sizes in cm, `In stock (N online)` wording, photo placeholder tiles,
  brand-red (#ED1D24) favicon. Redis env contract added (dormant, no values);
  alerts/accounts specced as T17-T19, per-store map as T16 (needs T8).
- Supabase migration still unapplied: direct host IPv6-only here, 18 pooler
  regions probed tenant-absent; owner paste in dashboard SQL editor (or region)
  unblocks T20 first sync. Hotlink images confirmed kept per owner.

## 2026-12-13 - Supabase LIVE (T20 done)
- Owner supplied the real pooler: aws-1-ap-northeast-2 (aws-1 prefix, not aws-0).
  Migration applied via session pooler; variants PK then fixed to
  (category, product_id, price_group, l2_id) — price groups 00/01 share l2Ids
  (77 collisions broke the first sync with HTTP 500).
- First sync complete and verified via anon REST counts: products 2005,
  variants 32849, stores 30, history_events 431 — exact match with latest.json.
  Daily sync step no longer continue-on-error. Frontend unchanged (static JSON).
- Next: colour/chip rescrape (run 49184264849) lands -> verify colorName +
  2005/2005 photos -> detail screenshot. GH_PAT still blocks T5 protection.

## 2026-12-14 - T8 store-stock probe RESOLVED
- Stealth-browser PDP capture: "Find in store" → /store-inventory page; searching
  a store fires GET /sg/api/commerce/v5/en/l2s/{l2Id}/stores?keyword={full store
  name}&unit=km&priceGroup={pg}&limit=5 — per-variant, per-store stockStatus.
  Keyword must be a full store name (absent/substring/single-char → HTTP 400);
  storeId is storelocator locationId (join stores.json on locationId).
  Replicated via plain curl_cffi (ION Orchard LOW_STOCK, Tampines Mall IN_STOCK
  for E491292 colour 09 size 004). Full evidence in research doc §7.
- Implemented fetch_store_stock() + --store-stock-sample N (default off; first N
  products/category × 5 flagship stores, l2Id cache across women/men copies);
  viewer detail renders sampled per-store rows. Full coverage = ticket T16
  (volume: ~26k unique l2Ids × stores — sampled/rotating design required).
- Also: CI gained live smoke step (5/category + validate); viewer fetch falls
  back ../data → ./data → /data for web/-root serving; githooks made executable.
- Next: colour/chip rescrape lands -> verify colorName + 2005/2005 photos ->
  E2E pass + detail screenshot. GH_PAT still blocks T5 protection.

## 2026-12-13 - rerun race lost push, rebase guard added
- Corrected run 49116765480: scrape+validate PERFECT (2,005 products, counts ==
  listing_totals all categories, packshot 1996/2005) but push rejected
  (fetch-first) because a human favicon commit landed on main mid-run.
- Fix: bot commit steps now `git pull --rebase origin main` before push.
  Rule until PR pipeline cutover: NO human pushes to main while a daily
  scrape run is in flight. Rerun dispatched after this fix; numbers from
  the lost run recorded here as expected baseline shape (women drifted
  874->873->872 during the day; totals are a moving target, reconcile
  against each run's own listing_totals).
