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
- Supabase Auth config-as-code is on main (supabase/config.jsonc: prod
  site_url + 4 redirect patterns). Live Auth is STILL
  http://localhost:3000 with an empty allowlist. On 2026-12-28 both
  chat-pasted PATs were tried via Management API (read-only GET only;
  token never printed): PATCH config/auth -> 403 "does not have the
  necessary privileges" for both, same as the L390 CLI login Dec 20-21.
  The production magic-link/watchlist signed-in test therefore remains
  blocked; the Dec 21 test proved the redirect lands on localhost.
  Exposed/disposable test users were hard-deleted 2026-12-21 (read-back
  empty; not re-read since).
- Daily Data Sync run 50469518131 completed successfully (verified Dec 27).

## Next

1. Apply the Supabase Auth config. Root cause (verified via Management API):
   the fleet's Supabase login and PATs belong to an account with the Developer
   role in this org; the Owner is a different account of Bryan's. Do not retry
   these tokens. From the Owner account: raise the Developer to Administrator
   (or set the URLs in the Dashboard), then
   `supabase config push --project-ref ezcduvruziaypcdzqigh`, read back, and
   retest production magic-link + watchlist, deleting the test user.
2. Rotate chat-pasted secrets: owner marked assume-done 2026-12-19;
   record only. Note the pasted PATs are read-only for Auth config but
   still broadly readable - rotate/revoke them in account settings.

## Waiting on Bryan

- Owner-account role change (or dashboard paste); then rerun the
  production magic-link/watchlist test.

## History

Tickets T1-T20: .agents/tickets/2026-12-13-smucourses-maturity-launch/tickets.md
(T7 ML backstop evaluated and rejected; heuristic packshot rule stands).
Decisions: JOURNAL.md. Detailed Dec 13 state: handoffs/2026-12-13-state-archive.md.
