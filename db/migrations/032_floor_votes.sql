-- Some legislatures (Pennsylvania's) print how each member voted in committee.
-- Those are kept, marked, and left out of what a voting record is measured by:
-- they are on the same bills as the floor votes, and only some members have them.
alter table roll_call add column in_committee boolean not null
  generated always as (coalesce(question, '') ~* '^committee vote|recommended by|waived by committee') stored;

create view floor_vote as
  select vc.person_id, vc.roll_call_id, vc.vote, vc.broke_with_party, rc.chamber, rc.held_on
  from vote_cast vc join roll_call rc on rc.id = vc.roll_call_id
  where not rc.in_committee;

create index evidence_roll_call on evidence (roll_call_id) where roll_call_id is not null;
