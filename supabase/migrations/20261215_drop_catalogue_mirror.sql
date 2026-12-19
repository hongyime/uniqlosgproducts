-- Identity-only slimming (2026-12-15, owner decision): catalogue mirror
-- tables dropped — git data/ is the single catalogue source of truth and
-- Supabase free-tier storage is reserved for account-driven data.
-- watchlist / alert_events / store_stock_snapshot are unaffected.

drop table if exists public.variants cascade;
drop table if exists public.products cascade;
drop table if exists public.stores cascade;
drop table if exists public.history_events cascade;
