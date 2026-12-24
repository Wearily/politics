-- Issues can be sorted three ways: one home topic, any number of everyday
-- groups that cut across topics, and the offices where they are decided.
alter table axis add column if not exists levels text[] not null default '{federal,state}'
  check (levels <@ array['federal','state','local'] and cardinality(levels) > 0);
alter table axis add column if not exists tags text[] not null default '{}';
create index if not exists axis_tags on axis using gin (tags);

create table if not exists issue_group (
  id        text primary key,
  name      text not null,
  position  int  not null
);
create table if not exists issue_group_axis (
  group_id  text not null references issue_group(id) on delete cascade,
  axis_id   text not null references axis(id) on delete cascade,
  position  int  not null,
  primary key (group_id, axis_id)
);
