-- California, Florida and Missouri also print how each member voted in committee.
-- Same treatment as Pennsylvania's (032): kept, marked, and not counted.
drop view floor_vote;
alter table roll_call drop column in_committee;
alter table roll_call add column in_committee boolean not null
  generated always as (coalesce(question, '') ~* ('^committee vote|recommended by|waived by committee|reported do (not )?pass'
    || '|^\[?(do (not )?pass|be adopted|placed on|with recommendation|that the|without (recommendation|further action))'
    || '|hearing|(passage|motion) in committee|^reconsideration\.$|^(un)?favorabl[ey]|^fav/|^submitted and reported'
    || '|\(.*committee\)$')) stored;
create view floor_vote as
  select vc.person_id, vc.roll_call_id, vc.vote, vc.broke_with_party, rc.chamber, rc.held_on
  from vote_cast vc join roll_call rc on rc.id = vc.roll_call_id
  where not rc.in_committee;
