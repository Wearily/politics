-- Races that are years off: who holds the seat today and what they have said
-- about running again, read from the national overview page of each election.
alter table race add column holder_id bigint references person(id) on delete set null;
alter table race add column holder_plans text
  check (holder_plans in ('running', 'undecided', 'retiring', 'term_limited'));
alter table race add column holder_source text;

-- Someone who holds the seat and has not said whether they will run is listed
-- in the race as 'undecided', so readers can compare themselves with them now.
alter table race_candidate drop constraint race_candidate_status_check;
alter table race_candidate add constraint race_candidate_status_check
  check (status in ('declared', 'exploring', 'interested', 'undecided'));
