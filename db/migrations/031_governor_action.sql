-- What a governor did with a bill that reached their desk. Only what the
-- state's own bill history says outright: "Signed by Governor", "Vetoed by
-- Governor". A bill that simply became law may have been left unsigned.
create table governor_action (
  bill_id    bigint primary key references bill(id) on delete cascade,
  person_id  bigint not null references person(id) on delete cascade,
  action     text not null check (action in ('signed', 'vetoed')),
  overridden boolean not null default false,
  acted_on   date,
  said       text not null                          -- the history line this was read from
);
create index governor_action_person on governor_action (person_id, acted_on desc);

alter table evidence drop constraint evidence_source_type_check;
alter table evidence add constraint evidence_source_type_check
  check (source_type in ('vote', 'sponsorship', 'cosponsorship', 'signature', 'veto', 'passage'));
