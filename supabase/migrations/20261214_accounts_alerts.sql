-- Accounts + alerts + store-stock snapshots (tickets T16-T19).
-- watchlist/alert_events are owner-only via RLS (auth.uid()); the daily
-- evaluator writes with the secret/service key (bypasses RLS). Catalogue
-- tables stay public-read. Apply after 20261213_catalogue_schema.sql.

create table if not exists public.watchlist (
    id            uuid primary key default gen_random_uuid(),
    user_id       uuid not null references auth.users (id) on delete cascade,
    category      text not null,
    product_id    text not null,
    price_group   text not null,
    l2_id         text,
    target_price  numeric,
    store_alert   boolean not null default false,
    created_at    timestamptz not null default now()
);
create index if not exists watchlist_user_idx on public.watchlist (user_id);

create table if not exists public.alert_events (
    id            uuid primary key default gen_random_uuid(),
    user_id       uuid not null references auth.users (id) on delete cascade,
    watchlist_id  uuid not null references public.watchlist (id) on delete cascade,
    alert_type    text not null,
    event_date    date not null,
    message       text not null,
    payload       jsonb not null default '{}'::jsonb,
    read_at       timestamptz,
    created_at    timestamptz not null default now(),
    unique (watchlist_id, alert_type, event_date)
);
create index if not exists alert_events_user_idx on public.alert_events (user_id, created_at desc);

create table if not exists public.store_stock_snapshot (
    l2_id        text not null,
    store_id     text not null,
    store_name   text,
    stock_status text not null,
    checked_at   timestamptz not null default now(),
    primary key (l2_id, store_id)
);

alter table public.watchlist           enable row level security;
alter table public.alert_events        enable row level security;
alter table public.store_stock_snapshot enable row level security;

drop policy if exists "owner all" on public.watchlist;
drop policy if exists "owner all" on public.alert_events;
drop policy if exists "public read" on public.store_stock_snapshot;

create policy "owner all" on public.watchlist
    for all to authenticated
    using (auth.uid() = user_id) with check (auth.uid() = user_id);
create policy "owner all" on public.alert_events
    for all to authenticated
    using (auth.uid() = user_id) with check (auth.uid() = user_id);
create policy "public read" on public.store_stock_snapshot
    for select to anon, authenticated using (true);

grant select, insert, update, delete on public.watchlist to authenticated;
grant select, insert, update, delete on public.alert_events to authenticated;
grant select on public.store_stock_snapshot to anon, authenticated;
