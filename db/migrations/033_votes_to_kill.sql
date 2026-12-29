-- Some legislatures vote on whether to kill a bill ("inexpedient to legislate",
-- "indefinitely postpone"). There a yes is a vote against the bill.
alter table roll_call drop constraint roll_call_vote_type_check;
alter table roll_call add constraint roll_call_vote_type_check
  check (vote_type in ('amendment', 'passage', 'against', 'cloture', 'nomination', 'procedural', 'other'));
