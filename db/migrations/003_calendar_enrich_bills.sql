-- Election calendar, everyday names and bill details.

-- Every dated election event the FEC lists for a race, as published.
create table election_calendar (
    id          bigint generated always as identity primary key,
    race_id     bigint not null references race(id) on delete cascade,
    event_type  text not null,              -- FEC code: P, R, G, GR, C, CON, SP, SR, SC
    event_name  text not null,
    held_on     date not null,
    party       text,
    notes       text,
    source      text not null,
    unique nulls not distinct (race_id, event_type, held_on, party)
);

-- Scheduled runoff dates. A runoff contest is created only if one was held.
alter table race
    add column primary_runoff_date date,
    add column general_runoff_date date;

alter table person
    add column display_name text,           -- the name people know them by
    add column website      text;

alter table bill
    add column policy_area text,
    add column subjects    jsonb;
