-- What a reader needs beside a yes or no: whether the bill had changed since
-- its official summary was written, who spoke for and against it, and why.
alter table roll_call add column text_change jsonb;     -- {"summary_of", "voted_on", "added": [headings], "removed": [headings], "replaced": bool}

-- Where the Congressional Record prints the debate before a vote.
create table floor_debate (
  roll_call_id bigint not null references roll_call(id) on delete cascade,
  granule      text not null,            -- 'CREC-2026-07-22-pt1-PgH5143'
  held_on      date not null,
  title        text not null,
  url          text not null,
  speakers     jsonb not null,           -- [{"bioguide", "said_as": "Mr. STEIL"}]
  primary key (roll_call_id, granule)
);

-- The reasons members gave, read from those debates and checked word for word.
create table vote_reason (
  roll_call_id bigint primary key references roll_call(id) on delete cascade,
  reading      jsonb not null
);
