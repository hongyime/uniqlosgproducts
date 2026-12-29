# STATE

## Current (2026-12-28)

- Live: daily scrape -> data PRs -> Vercel viewer (uniqlosgproducts.hong-yi.me
  + .vercel.app). Production serves the 2026-12-27 catalogue snapshot
  (1,988 products, generated_at 2026-12-27T11:19Z; verified live 2026-12-28).
  Supabase is identity-only (watchlist/alerts).
- Backlog swept 2026-12-28 (owner full-send): PR #55 merged the checked-merge
  fallback + Supabase config-as-code; newest data PRs #53/#54 merged; all
  Dependabot PRs #38-42 merged; superseded Dec 22-26 data PRs #43-52 closed.
  Zero open PRs. Tests 78/78, validate_latest green on Dec 27 data.
- CodeQL: analyze pin aligned to the same action SHA as init/autobuild
  (Dependabot never bumped analyze; version mismatch failed every run).
- Supabase Auth: live config applied 2026-12-28 from supabase/config.jsonc
  (prod site_url + 4 redirect patterns, read back). The fleet login is now
  Administrator in the org. Production test with a disposable user passed:
  admin-generated magic link lands on prod signed in; watchlist add, reload,
  remove, sign-out OK; user deleted (read-back 404). Emailed sign-up link from
  the Sign in form confirmed by the owner (verified in auth.users).
- Daily Data Sync run 50469518131 completed successfully (verified Dec 27).

## Next

No open tasks. Owner declined rotating the chat-pasted tokens (2026-12-28).

## Waiting on Bryan

Nothing.

## History

Tickets T1-T20: .agents/tickets/2026-12-13-smucourses-maturity-launch/tickets.md
(T7 ML backstop evaluated and rejected; heuristic packshot rule stands).
Decisions: JOURNAL.md. Detailed Dec 13 state: handoffs/2026-12-13-state-archive.md.
