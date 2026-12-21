-- Some state legislative districts elect more than one member at once
-- (Arizona's House elects two per district, Maryland's up to three).
alter table race add column if not exists seats integer not null default 1 check (seats > 0);
