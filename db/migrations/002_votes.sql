-- Details needed once real roll-call data was loaded.

alter table bill alter column title drop not null;

alter table roll_call
    add column description          text,     -- what was being voted on
    add column majority_requirement text,     -- '1/2', '3/5', '2/3'
    add column clerk_session        int,      -- the chamber's own numbering,
    add column clerk_number         int;      -- used to link to the official page

-- Scores from outside projects, kept for checking our positions against.
create table external_score (
    person_id   bigint not null references person(id) on delete cascade,
    source      text not null,              -- 'voteview'
    measure     text not null,              -- 'nominate_dim1', ...
    period      text not null,              -- congress number
    value       numeric not null,
    primary key (person_id, source, measure, period)
);
