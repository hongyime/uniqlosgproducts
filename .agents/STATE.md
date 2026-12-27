# STATE

## Current (2026-12-27)

- Live: daily scrape -> data PRs -> Vercel viewer (uniqlosgproducts.hong-yi.me
  + .vercel.app, HTTP 200 verified 2026-12-27). Supabase is identity-only
  (watchlist/alerts). Production serves the 2026-12-21 catalogue snapshot
  (2,047 products, generated_at 2026-12-21T11:40Z, PR #37 on main b92c994).
- Auto-merge backlog: PRs #38-54 open (Dependabot workflow bumps + Dec 22-27
  catalogue/store-stock data), checks pass and sampled heads are clean, but
  none merged. Root cause: classic branch protection is absent (protection
  API 404, no rulesets), so checked-bot-merge refused every head with
  "a required Build Check / Build result is missing" (seen in Dec 27 run
  logs for PR #54). PRs #33-37 merged manually by the owner instead.
  Fix (this commit): required_contexts() falls back to the group's required
  checks (data-sync Build+Vercel, others Build) when protection reports no
  contexts; decision remains fail-closed on the exact head. Tests 78/78;
  dry-run inspect on PRs #53/#54/#42 = eligible, no merge performed.
- Supabase Auth config-as-code: desired production site_url + 4 redirect
  patterns are in supabase/config.jsonc (local commit following this one,
  not pushed). Live Auth remains http://localhost:3000 with no allowlist:
  Dec 20-21 attempts (CLI config push, Management API, dashboard session,
  Vercel env) all failed because the L390 identity lacks
  auth_config_write/project_admin_write and no Management PAT exists in
  Vercel env. Production magic-link test redirected to localhost, so the
  signed-in/watchlist production test is still blocked. Exposed and
  disposable test users were hard-deleted 2026-12-21 with empty read-backs
  (not re-read 2026-12-27; production access was out of scope for the
  resume pass).
- Daily Data Sync run 50469518131 completed successfully (verified
  2026-12-27). .env.tpl is already on origin (b92c994); the duplicate
  staged copy from the interrupted Dec 21 session was dropped on resume.
- Resume pass (2026-12-27, Codex session 01a28773 on T14): repo fast-forwarded
  to origin/main, truncated staged STATE repaired, tests green before and
  after (76/76 baseline, 78/78 with fix). Finished Dec 13-19 sections moved
  out of STATE per AGENTS.md; decisions remain in JOURNAL.md, git log, and
  .agents/handoffs/2026-12-13-state-archive.md.

## Next

1. Push the two local resume commits via PR and merge (deploy step, owner
   approval). After the checked-merge fix lands, auto-merge sweeps the
   backlog; otherwise restore classic branch protection (Build+Vercel,
   admins enforced) instead. Either fixes the gate, not both needed.
   Merge data PRs in date order and close superseded ones.
2. Apply the Supabase Auth config with an identity holding
   auth_config_write/project_admin_write
   (`supabase config push --project-ref ezcduvruziaypcdzqigh`, then pull
   read-back), then retest production magic-link + watchlist
   add/reload/remove and delete the disposable test user.
3. Rotate chat-pasted secrets: owner marked assume-done 2026-12-19; kept
   here as an owner record only.

## Waiting on Bryan

- Approval to push/merge and deploy, plus a Supabase identity with
  auth_config_write (or dashboard paste of site_url + the 4 patterns).

## History

Tickets T1-T20: .agents/tickets/2026-12-13-smucourses-maturity-launch/tickets.md
(T7 ML backstop evaluated and rejected; heuristic packshot rule stands).
Decisions: JOURNAL.md. Detailed Dec 13 state: handoffs/2026-12-13-state-archive.md.
