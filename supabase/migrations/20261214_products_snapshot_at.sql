-- Track which snapshot each product row came from. Same-day re-syncs with a
-- date-only delete threshold left ghost rows (products that vanished between
-- two scrapes on the same date); timestamp comparison fixes the sweep.

alter table public.products
    add column if not exists snapshot_at timestamptz;
