-- The committees each member of Congress sits on now. Replaced as a whole on
-- every load, so someone who leaves a committee, or Congress, drops off.
create table committee_seat (
  person_id  bigint not null references person(id) on delete cascade,
  code       text not null,                 -- 'SSAF', as the congress-legislators files number them
  name       text not null,                 -- 'Agriculture, Nutrition, and Forestry'
  url        text,
  role       text check (role in ('Chair', 'Ranking member', 'Vice chair')),
  subcommittees text[] not null default '{}',
  primary key (person_id, code)
);
