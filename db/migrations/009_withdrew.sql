-- A candidate who ended their campaign before the contest they were running in.
-- Some withdrew too late to come off the ballot and still have a result.
alter table race_candidate add column if not exists withdrew boolean not null default false;
alter table race_candidate add column if not exists withdrew_source text;
