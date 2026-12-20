-- An issue that matters in one race only (a pipeline, a dam, a base closing).
-- It is a scale like any other, tied to its race, and stays out of the
-- general quiz and the national map.
alter table axis add column if not exists race_id bigint references race(id) on delete cascade;
alter table axis add column if not exists detail jsonb;     -- question, why, sources, who added it
