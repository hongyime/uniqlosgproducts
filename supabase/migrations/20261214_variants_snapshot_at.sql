-- Same ghost-sweep treatment for variants: stamp each row with the snapshot
-- that produced it; sync deletes rows stamped by older snapshots.

alter table public.variants
    add column if not exists snapshot_at timestamptz;
