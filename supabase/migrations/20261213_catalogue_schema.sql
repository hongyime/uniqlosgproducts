-- Catalogue mirror schema for uniqlosgproducts (ticket: Supabase setup).
-- Mirrors data/latest.json (products + variants + stores) and data/history.jsonl.
-- Identity: (category, product_id, price_group) — the same listing can exist
-- under both women and men; variants are unique per (category, l2_id).
-- Apply with psql or the Supabase SQL editor. No secrets live in this file.
-- NOTE (2026-12-15): catalogue tables dropped by 20261215_drop_catalogue_mirror.sql
-- (identity-only slimming); kept for history. Fresh installs should skip this file.

create extension if not exists pgcrypto;

create table if not exists public.products (
    category          text        not null,
    product_id        text        not null,
    price_group       text        not null,
    name              text,
    photo_url         text,
    store_stock_only  boolean,
    first_seen        date        not null,
    last_seen         date        not null,
    snapshot_at       timestamptz,
    updated_at        timestamptz not null default now(),
    primary key (category, product_id, price_group)
);

create table if not exists public.variants (
    category     text   not null,
    l2_id        text   not null,
    product_id   text   not null,
    price_group  text   not null,
    color        text,
    color_name   text,
    size         text,
    status_code  text,
    quantity     integer,
    back_in_stock boolean,
    price        numeric,
    promo        numeric,
    updated_at   timestamptz not null default now(),
    snapshot_at  timestamptz,
    primary key (category, product_id, price_group, l2_id),
    foreign key (category, product_id, price_group)
        references public.products (category, product_id, price_group)
        on delete cascade
);
create index if not exists variants_product_idx
    on public.variants (category, product_id, price_group);

create table if not exists public.stores (
    store_id    text primary key,
    name        text,
    address     text,
    latitude    double precision,
    longitude   double precision,
    raw         jsonb not null default '{}'::jsonb,
    updated_at  timestamptz not null default now()
);

create table if not exists public.history_events (
    event_date  date not null,
    category    text not null default '',
    product_id  text not null,
    price_group text not null,
    l2_id       text not null default '',
    field       text not null,
    from_value  jsonb,
    to_value    jsonb,
    primary key (event_date, category, product_id, price_group, l2_id, field)
);
create index if not exists history_events_product_idx
    on public.history_events (product_id, price_group, event_date);

-- Public read through the publishable/anon key; writes only via secret key
-- (service role bypasses RLS) from the daily sync job.
alter table public.products       enable row level security;
alter table public.variants       enable row level security;
alter table public.stores         enable row level security;
alter table public.history_events enable row level security;

drop policy if exists "public read" on public.products;
drop policy if exists "public read" on public.variants;
drop policy if exists "public read" on public.stores;
drop policy if exists "public read" on public.history_events;

create policy "public read" on public.products
    for select to anon using (true);
create policy "public read" on public.variants
    for select to anon using (true);
create policy "public read" on public.stores
    for select to anon using (true);
create policy "public read" on public.history_events
    for select to anon using (true);
