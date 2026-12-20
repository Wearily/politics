-- State legislatures: roll calls come from Open States, which names each one
-- by its own id rather than a number in a chamber's sequence.
alter table roll_call add column if not exists source_id text;
create unique index if not exists roll_call_source_id on roll_call (source_id) where source_id is not null;
alter table office_term add column if not exists is_current boolean not null default false;
