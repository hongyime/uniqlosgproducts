-- Fix variants PK: price groups 00/01 of the same product share l2Ids
-- (77 collisions measured in the 2026-12-13 snapshot), so (category, l2_id)
-- is not unique. Full catalogue identity is unique by construction.

alter table public.variants drop constraint variants_pkey;
alter table public.variants
    add primary key (category, product_id, price_group, l2_id);
