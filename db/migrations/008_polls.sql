-- Opinion polls and outside trackers' averages, one row each, tied to the
-- contest they ask about. kind 'poll' is one survey; kind 'average' is a
-- named tracker's own average on the date given.
create table poll (
    id              bigint generated always as identity primary key,
    contest_id      bigint not null references contest(id) on delete cascade,
    kind            text not null check (kind in ('poll', 'average')),
    pollster        text not null,
    partisan        text check (partisan in ('R', 'D')),   -- marked as done for that side
    sponsor         text,                                  -- who paid, when the source says
    start_date      date,
    end_date        date not null,
    sample_size     integer,
    population      text,                                  -- LV likely voters, RV registered voters, A adults
    margin_of_error numeric,
    undecided       numeric,
    source_url      text,                                  -- the poll's own release
    source_page     text not null                          -- where the row was read
);
create index poll_contest on poll (contest_id, end_date);

create table poll_value (
    poll_id   bigint not null references poll(id) on delete cascade,
    person_id bigint not null references person(id) on delete cascade,
    percent   numeric not null,
    primary key (poll_id, person_id)
);
