# Tickets: smucourses-maturity launch (baseline + deploy + hardening)

Source: `SPEC.md` + `docs/research/04-uniqlo-sg-product-tracker.md` + smucourses inventory (`/home/bryan/Projects/smucourses`, `docs/scraper-pattern.md` there) · Created: 2026-12-13 · Status: **APPROVED by owner 2026-12-13, executing** · Owner directive: **T8 deferred to last and excluded from this completion pass** (all other tickets full-send)

## Locked decisions (owner, 2026-12-13)

- Daily cadence (one serial full pass/day, courtesy volume). Not sub-daily unless owner reopens.
- GitHub-hosted runners only. **No self-hosted runner.**
- Full-catalogue baseline first; smucourses-level maturity = branch protection + PR data-sync + checked auto-merge + tests + evaluation gates.
- **No UniQlo credentials to agents, ever** (SPEC V5). T4 uses an interactive owner-present browser session / owner-scrubbed HAR.
- Design: UniQlo design-*theory* principles only (white canvas, rationed red signal, price-forward tabular type, hard corners, dense grid). No logo, fonts, assets, copy, or code from uniqlo.com.

## Option A vs B — why the plan picks B, and why smucourses keeps B too

- **A (current direct-push + validation gate)** is sufficient *safety* for this viewer: the page fetches JSON at runtime, so bad data renders ugly but cannot break a build — there is almost nothing to build. `validate_latest.py` is the real gate; the checkpoint commit preserves progress on failure.
- **B (smucourses PR pipeline)** buys different things: a reviewable daily diff, a Vercel preview of the exact data before prod, rollback by closing a PR, and no bot/human commit races on `main`. Costs: a PAT to maintain, daily PR noise, checked-merge code to maintain, cutover risk.
- **Should smucourses drop to A? No.** Its data is baked into a Next.js SSG build: corrupt JSON can fail the build or ship a broken site, so its Build+Vercel check contexts are load-bearing. Same principle — *gate what can actually break* — different mechanics.
- Owner directed smucourses maturity here, so this plan implements **B**. Review point **D1**: if owner prefers A-level effort for this repo, tickets T2–T5 collapse (keep direct push forever; T12 stands alone).

## Akamai operating parameters (from research, implemented 2026-12-13)

| Control | Value |
|---|---|
| Impersonation | `impersonate="chrome"` alias; **no manual UA/Accept/Referer** (fingerprint owns them) |
| Dependency | `curl-cffi==0.17.1` pinned; upgrade deliberately + smoke test |
| Session | One `Session` for the whole pass; one fixed fingerprint target; never randomized |
| Concurrency / delay | Serial; 0.7s + uniform jitter per successful call |
| Retries | ≤4 attempts; retryable: transport errors, 429/5xx, `status:"nok"`; backoff full-jitter capped 60s; `Retry-After` is a floor |
| Stop condition | Exhausted retries raise loudly; validate gate blocks the commit; checkpoint-only commit preserves progress |
| Rotation | **None.** No IP/proxy rotation, no fingerprint rotation, no sensor/CAPTCHA solving |

## Done 2026-12-13 (this batch — not tickets)

- Scraper: same-date checkpoint/resume, atomic idempotent writes (sorted output; proven byte-identical reruns except `generated_at`), dedupe by `(productId, priceGroup)`, pagination re-reads API `total` per page (catalogue totals move daily: women 875→874 within hours), per-variant SKUs (`l2Id`) preserved.
- `scripts/validate_latest.py` contract gate wired into cron (pre-commit) + CI; checkpoint-only commit on failure.
- 13 unit tests (`scripts/tests/`): packshot rule, header invariant, dedupe, pagination, retry, checkpoint, atomic write.
- Vercel: project `uniqlosgproducts` (`prj_ct3jmiR67gmLSuZroDSziCJNcBy6`), Git-connected, domain `uniqlosgproducts.hong-yi.me` verified + cert issued (exp. 2027-03-13); both URLs HTTP 200.
- Viewer phase 1: UniQlo-theory tokens, category chips, in-stock filter, sale-price signalling.
- Baseline: first dispatch cancelled (old UA headers); redispatched after fix — GitHub run `49074595383` (see T1).

## Tickets (execution order; every ticket: done = acceptance passes AND no existing test breaks)

### T1: Baseline reconciliation + threshold tuning
- Depends on: baseline run `49074595383` completing
- Files: `data/latest.json` (evidence), `scripts/validate_latest.py`, `.agents/JOURNAL.md`
- Do: Reconcile kept counts vs the run's `listing_totals`; record runtime, file size, packshot coverage, empty-variant rate. Tune `MIN_PACKSHOT_COVERAGE` / `MAX_EMPTY_VARIANT_RATE` from observed baseline with headroom, with rationale comment.
- Acceptance: `python scripts/validate_latest.py data/latest.json` passes on the full file; JOURNAL entry carries counts/totals/runtime/size/thresholds.

### T2: Data-sync PR pipeline (dry-run alongside direct push)
- Depends on: T1 (stable contract); Owner action O2 (PAT)
- Files: `.github/workflows/data_sync.yml` (new), `.github/workflows/daily_scrape.yml` (unchanged until T5)
- Do: Adapt smucourses `data_sync.yml`: cron `17 3 * * *` + dispatch → scrape → validate → commit data files to `data-sync/<YYYY-MM-DD>` (force-push) → open/update PR to `main` via `GH_PAT`. Keep the existing direct-push workflow running in parallel until cutover; disable one of them by schedule during dry-run to avoid double-scrape cost (dispatch-only dry runs).
- Acceptance: Manual dispatch creates branch + PR containing only `data/latest.json`, `data/stores.json`, `data/checkpoint-*.jsonl`; PR triggers CI + Vercel checks; no direct `main` commit from the new workflow.

### T3: Checked auto-merge script + decision tests
- Depends on: T2
- Files: `.github/scripts/checked-bot-merge.py` (new), `scripts/tests/test_checked_bot_merge.py` (new)
- Do: Port smucourses' gate, adapted: `--group data-sync`; author allowlist bypass only for the group; head ref prefix `data-sync/`; every changed file under `data/` allowlist (`latest.json`, `stores.json`, `checkpoint-*.jsonl`); base = default branch; not draft/fork; head-SHA re-check after fetching checks; required contexts `Build` + `Vercel` present and SUCCESS on the exact head; `mergeable` + `mergeable_state == clean`; re-fetch + re-decide before squash-merge REST PUT with exact SHA; fail-closed on any exception; manual gh pagination. Port the smucourses decision-test matrix (eligible / wrong path / wrong branch / missing required check / stale SHA / draft / fork).
- Acceptance: `python -m unittest discover -s scripts/tests` green incl. new file; script's dry decision log on the T2 test PR says eligible only when all conditions hold.

### T4: Auto-merge trigger workflow
- Depends on: T3
- Files: `.github/workflows/auto-merge-data-sync.yml` (new)
- Do: Trigger on `workflow_run` (CI + Vercel-related), `status`, `workflow_dispatch` — never `pull_request`. Checkout default branch sparse `.github/scripts` with `persist-credentials: false`; run `checked-bot-merge.py --group data-sync` in a non-cancellable concurrency group.
- Acceptance: T2 test PR auto-merges only after Build+Vercel pass on its exact head; a PR with deliberately broken data (validate fails) stays open unmerged.

### T5: Cutover — branch protection LAST
- Depends on: T2, T3, T4 dry-run passes; Owner action O4 (Vercel context name confirmed)
- Files: GitHub settings via `gh api` (no repo files except STATE/JOURNAL + workflow cleanup)
- Do: Rename CI job to `Build` for parity (in `ci.yml`); protect `main`: required contexts `Build` + `Vercel`, `enforce_admins: true`, `strict: false`, no force pushes/deletions. Then retire the direct-push steps in `daily_scrape.yml` (keep the workflow as the PR-pipeline trigger or fold into `data_sync.yml`). Backlog sweep: merge newest `data-sync/*` via the checked script, close superseded branches.
- Acceptance: `gh api repos/hongyime/uniqlosgproducts/branches/main/protection` shows both contexts enforced; a direct push to `main` is rejected; the next scheduled run merges itself end-to-end (branch → PR → checks → checked merge → Vercel prod).

### T6: History store (delta log)
- Depends on: T1
- Files: `scripts/scrape_uniqlo.py`, `scripts/history.py` (new), `data/history.jsonl`, `scripts/tests/test_history.py`
- Do: First evaluate (record in JOURNAL): git-history-only vs append-only delta log vs dated snapshots in R2. Default: append-only `data/history.jsonl` recording per-run changes only (productId + l2Id, date, price/promo/statusCode from→to), same-date replace semantics for idempotent reruns. Backfill by replaying `latest.json` git history from baseline onward (idempotent script). Size guard: if churn projection exceeds ~5 MB/yr, stop and re-evaluate before committing history.
- Acceptance: Backfill runs twice → identical file; spot-check one known price change against `git log -p` evidence; tests green; viewer chart (T8) can consume it.

#### T6 evaluation (2026-12-13)

- **Option chosen: append-only delta `data/history.jsonl`** (over git-history-only and full dated snapshots in R2). Git history already keeps a full `latest.json` per commit but is not queryable by the viewer and couples history to commit hygiene; dated snapshots duplicate ~7 MB/day. A delta log stores only what changed — `(date, productId, priceGroup, l2Id, field, from, to)` for `price`/`promo`/`statusCode`, plus `product_added`/`product_removed` — is append-only, and is directly consumable by the T8 chart.
- **Size estimate:** ~2,000 products × ~5 variants ≈ 10k variants/day; ~130 B/entry. ~100 changed entries/day ≈ 13 KB/day ≈ **4.7 MB/yr** (just under the 5 MB guard); ~400/day ≈ 19 MB/yr (over guard → stop and re-evaluate before committing). First-day baseline (all products added) ≈ 200 KB one-off. Measure real churn once the baseline lands; if a month projects >5 MB/yr, re-evaluate per the ticket.
- **Implementation note:** `scripts/history.py` is stdlib-only (no `curl_cffi` import); the scraper hook is one `record_history()` call after the full write, skipped for `--max-products` smoke runs, and treats a missing/corrupt previous `latest.json` as a fresh baseline. Same-date re-append replaces that date's entries, so reruns are byte-identical. No backfill from git history yet (baseline not landed): `history.backfill()` exists but is unrun.

### T7: ML backstop evaluation (SPEC T5)
- Depends on: T1
- Files: `scripts/face_backstop.py` (new, offline/manual), `docs/research/` addendum
- Do: Sample ≥300 kept packshots across categories; run a local face/person detector (model + licence recorded); measure heuristic false-keep rate (kept image containing a person). Integrate into the daily path only if false-keep > 1%; otherwise keep as a periodic audit (separate `workflow_dispatch` workflow, GitHub-hosted).
- Acceptance: Eval report with sample size, detector, false-keep/drop rates in `docs/research/`; decision recorded in JOURNAL; fixture-image tests for the detector wrapper.

### T8: Per-store stock capture (SPEC T4)
- Depends on: owner session slot (O3); no token dependency
- Files: `docs/research/04-uniqlo-sg-product-tracker.md` (§7 update), `scripts/scrape_uniqlo.py` (only if endpoint found, behind a flag)
- Do: Interactive browser session with owner present (owner logs in themselves if prompted — agents never receive credentials). Open a PDP "Find in store", select a store (e.g. ION Orchard `11300002`), capture resulting request host/path/params; owner exports and scrubs HAR before sharing (strip cookies). If an endpoint exists: design the cheapest courtesy-safe form (per-store × variant multiplies volume by up to 30× — propose a store subset + weekly cadence, owner approves before enabling). If none exists for SG: document the negative result and close T4 as online-only.
- Acceptance: Research doc §7 updated with capture evidence or a substantiated negative; `git grep` finds no credential/cookie material in repo history additions.

### T9: Webapp phase 2 (design system + features)
- Depends on: T1 (full-data performance); T6 only for the history-chart slice
- Files: `DESIGN.md` (new), `web/index.html`, `vercel.json` (only if routing changes)
- Do: Write `DESIGN.md` (frontend-skill brief: primary action, priorities, layout line, tokens from the UniQlo-theory research — canvas/ink/signal `#d32820` family, geometric-neutral sans stack, tabular prices, hard corners, 2/3/4-up grid, 150/250/350ms motion, reduced-motion). Features: search distinct from filters (never conflate sort/filter), category filter (exists phase 1), product detail with colour×size variant matrix (price/promo/stock per SKU `l2Id`), stores section from `stores.json`, history chart (T6 slice), pagination/virtualization if full-payload render exceeds budget. Decision gate inside the ticket: stay single-file static vs adopt a framework — default static; chunk `latest.json` per category only if payload/render measured too heavy.
- Acceptance: `/visual-qa` PASS at 390px + 1440px incl. WCAG 2.2 AA table (contrast/focus/targets/keyboard/reflow); filtering 2,009 products feels instant (<100ms local); no brand assets/fonts/copy lifted.

### T10: Akamai resilience ops
- Depends on: T1
- Files: `README.md` (runbook section), `.github/workflows/daily_scrape.yml` / `data_sync.yml`, dependabot config
- Do: (a) Bare-client probe from research F15: one plain request vs 20 serial bare requests — record whether TLS impersonation is load-bearing at volume; keep curl_cffi regardless. (b) Evaluate `/stock` endpoint for a possible watchlist stock-only pass (payload saving confirmed; request-count saving is nil — only adopt if a watchlist feature is approved). (c) `curl-cffi` upgrade procedure: dependabot bump PR → CI unit tests + maintainer smoke (`--max-products 5`) → merge. (d) Runbook: refusal signals, 3-consecutive-refusal abort, checkpoint resume procedure, fingerprint-drift symptom (403/`nok` storm) and response (pin holds, wait a day, escalate to browser-tier per research doc — never rotate IPs/fingerprints).
- Acceptance: Runbook section merged; probe results recorded in JOURNAL; dependabot configured for pip `curl-cffi` monthly.

### T11: Observability + evaluation gates
- Depends on: T5 (post-cutover) — freshness SLO needs the PR pipeline live
- Files: `.github/workflows/heartbeat.yml`, `.github/scripts/branch-heartbeat.py`, `vercel.json` (heartbeat deployment exception), failure-issue step in scrape workflows
- Do: Adapt smucourses heartbeat: weekly activity commit to `automation/heartbeat` branch carrying no app files, with `deploymentEnabled: false` for that branch in `vercel.json`; CI validates the opt-in config. Failed daily run (scrape or validate) opens a deduped GitHub issue with run link. SLOs checked weekly: `latest.json` age < 36h at last successful run; counts reconcile; packshot coverage ≥ T1-tuned threshold.
- Acceptance: Heartbeat branch produces zero Vercel deployments; forced validate failure on a test PR → exactly one issue opened; SLO breach on stale data is visible without reading Actions logs.

### T12: Closeout
- Depends on: T1 minimum; T2–T11 as they land
- Files: `README.md`, `SPEC.md`, `docs/research/04-*.md` addendum, `.agents/STATE.md`/`JOURNAL.md`
- Do: README deploy/runbook section (URLs, baseline command, checkpoint semantics); SPEC status + T4/T5 outcomes; record the Vercel-cleanup decision — adopt smucourses' deploy cleanup only if deployment storage actually grows (expected: skip for a ~7 MB static payload; revisit at 10×); final drift check (`check` skill) spec-vs-code.
- Acceptance: A fresh agent can reproduce baseline + deploy from README alone; drift report shows no unexplained violations.

## Evaluation gates (apply to every ticket)

- Done = acceptance command passes **and** full test suite still green **and** CI green on the PR.
- Data tickets additionally: `validate_latest.py` green on the committed full file; counts reconcile with API totals from the same run's log.
- Deploy tickets additionally: both public URLs HTTP 200, TLS valid, viewers render the new commit's data (`generated_at` matches).
- T5 cutover additionally: one full unattended daily cycle branch→PR→merge→prod observed before declaring maturity done.

## Owner actions (review blockers marked ★)

- **O1 ★** Review this plan; confirm B (default) vs A-collapse (D1), and T9's static-vs-framework default.
- **O2 ★ (for T2+)** Create a fine-grained GitHub PAT scoped to `hongyime/uniqlosgproducts` only (Contents: read/write, Pull requests: read/write; Issues: read/write if T11 wanted) and add it as Actions secret `GH_PAT` in repo settings — never paste tokens into chat or files. (Needed because `GITHUB_TOKEN`-authored PRs don't trigger checks.)
- **O3 (for T8)** One ~30-min interactive browser slot, owner present; HAR scrubbed by owner before sharing. No credentials to agents at any point.
- **O4 (for T5)** Confirm the Vercel check context name on the first PR (expected: `Vercel`) before enabling protection.

## Addendum 2026-12-13 round 2 (owner directives)

Owner decisions: **hotlinked CDN images stay** (no Supabase Storage mirroring now); **Redis joins the env** for the alerts/accounts phase; complete the Supabase migration + first sync; every product photo must render; colour *names* not codes; kids sizes shown as cm; stock column explained; per-store availability + map after T8; product names in CAPS; favicon in brand red.

### T13: Variant display correctness — DONE in code 2026-12-13 (data populates next scrape)
- Files: `scripts/scrape_uniqlo.py`, `web/index.html`, `scripts/tests/test_scrape_uniqlo.py`
- Do: merge listing `colors[].name` (measured: 22=ORANGE, 67=BLUE) into variants as `colorName`; viewer shows `Orange (22)` with `Colour 22` fallback; kids/baby numeric sizes suffixed `cm` (110–160 = height cm); stock cell reads `In stock (N online)` / `Low stock` / `Out of stock` — the quantity is *online DC stock* (API caps ~11), not per-store (that is T8/T16); fix detail lookup keyed by productId only (shared women/men copies opened the wrong department) → composite `(category, productId, priceGroup)`.
- Acceptance: unit tests for colour merge; detail screenshot post-rescrape shows `Orange (22)`, `160 cm`, online-stock wording.

### T14: Photo completeness — DONE in code 2026-12-13 (data populates next scrape)
- Files: `scripts/scrape_uniqlo.py` (`packshot()`), `web/index.html`
- Do: fallback chain main(no `model[]`) → sub(no `model[]`) → chip swatch (garment-only crop; 9 measured listings are chip-only). Viewer renders a placeholder tile if still null. Live audit baseline: 1,692 imgs, 0 broken, 7–9 blank cards (the null-photo set).
- Acceptance: next scrape photo coverage 2005/2005; former nulls (e.g. E475386-001) render chip photos.

### T15: Brand polish — DONE 2026-12-13
- Favicon: brand-red `#ED1D24` rounded square + white U (inline SVG). Product names uppercase via CSS `text-transform` (data untouched).

### T16: Per-store stock + map — depends on T8
- Files: scraper store-stock extension (flagged), `web/index.html` detail, `data/stores.json` (already 30 SG stores with lat/lng)
- Do: once T8 isolates the endpoint, fetch per-store availability for an owner-approved store subset (volume = stores × variants; courtesy review first — likely top stores, weekly). Detail view gains per-store stock rows + map (OpenStreetMap/Leaflet tiles, no API key) pinned from `stores.json` coordinates. Online stock remains the default signal.
- Acceptance: detail shows real per-store rows matching PDP capture; map pins within metres of store addresses.

### T17: Accounts (Supabase Auth) — specced, not started
- Do: email magic-link auth; SQL: `watchlist(user_id, category, product_id, price_group, l2_id nullable, target_price, created_at)` + `profiles`, RLS owner-only; Vercel route handlers for callback/session; publishable key in browser, secret key server-only. Requires T20 schema applied.
- Acceptance: sign-in/out on both domains; anon key cannot read another user's watchlist (RLS verified by direct REST probes).

### T18: Alerts — specced, depends T17+T19+T20
- Do: daily sync diff (history deltas + Supabase mirror) matched against watchlist → `alert_events` rows (dedupe per watch+event in Redis); email delivery (provider TBD by owner) + in-app alert list. Price-drop and back-in-stock triggers first.
- Acceptance: test watch on a product with a known next-day price/status change fires exactly one alert; rerun fires none.

### T19: Redis env (Upstash) — env contract added 2026-12-13, values dormant
- Files: `.env.example` (`UPSTASH_REDIS_REST_URL/TOKEN`), GitHub/Vercel secrets when owner provides them via UI
- Do: server-side only; used for alert dedupe/rate-limiting and short-TTL caching once T17/T18 land. Every code path must fail open (feature off) when env is unset.
- Acceptance: no dormant code breaks current static serving; presence-checked at boot.

### T20: Supabase migration + first sync — IN PROGRESS (blocked on dashboard paste)
- State: keys verified valid via REST; schema file ready; sync script dry-run proven (2005 products / 32,849 variants / 30 stores / 431 history). Direct PG host is IPv6-only from the lead network and no tested pooler region hosts the tenant (18 regions probed), so DDL needs the dashboard SQL editor (or the project region + a reachable connection path from owner).
- Acceptance: anon REST counts match `latest.json`; remove `continue-on-error` from the daily sync step; next scheduled sync green unguarded.
