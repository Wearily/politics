-- Where a campaign's money came from, as the campaign and outside groups
-- reported it to the FEC. Three views of the same race:
--   finance_summary   the campaign's own totals by kind of source
--   committee_gift    each PAC, party or other committee that gave to it
--   outside_spending  groups that spent on their own for or against the person

create table finance_summary (
    race_id           bigint not null references race(id) on delete cascade,
    person_id         bigint not null references person(id) on delete cascade,
    as_of             date,
    total_receipts    numeric not null,
    individual_small  numeric not null,   -- from people who gave $200 or less in total (not itemized)
    individual_large  numeric not null,   -- from people who gave more than $200 (itemized)
    committees        numeric not null,   -- PACs and other candidates' committees
    party             numeric not null,
    candidate_self    numeric not null,   -- the candidate's own gifts and loans
    transfers         numeric not null,   -- from the candidate's other committees, joint fundraising included
    other             numeric not null,   -- other loans, refunds received, interest
    -- from the itemized donations file; null until that step has run
    large_in_state    numeric,
    large_out_state   numeric,
    primary key (race_id, person_id)
);

create table committee_gift (
    race_id        bigint not null references race(id) on delete cascade,
    person_id      bigint not null references person(id) on delete cascade,
    committee_id   text not null,
    committee_name text not null,
    connected_org  text,                 -- the company, union or group that runs the PAC, if any
    category       text not null,
    amount         numeric not null,
    primary key (race_id, person_id, committee_id)
);

create table outside_spending (
    race_id      bigint not null references race(id) on delete cascade,
    person_id    bigint not null references person(id) on delete cascade,
    spender_id   text not null,
    spender_name text not null,
    category     text not null,
    supports     boolean not null,       -- true: spent to help the person; false: spent against them
    amount       numeric not null,
    -- true: a party's spending agreed with the campaign (legal for parties, up to a limit);
    -- false: independent spending, which may not be coordinated with the campaign
    coordinated  boolean not null default false,
    primary key (race_id, person_id, spender_id, supports, coordinated)
);

create table donor_employer (
    race_id    bigint not null references race(id) on delete cascade,
    person_id  bigint not null references person(id) on delete cascade,
    employer   text not null,
    amount     numeric not null,
    donors     integer not null,
    primary key (race_id, person_id, employer)
);
