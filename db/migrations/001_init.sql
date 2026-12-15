-- Core schema. See docs/1-candidate-positions.md for what each table is for.
-- Text columns with CHECK lists are used instead of enum types so a new value
-- is a one-line migration.

create extension if not exists pg_trgm;
create extension if not exists unaccent;

-- ---------------------------------------------------------------- taxonomy

create table topic (
    id          text primary key,
    name        text not null,
    position    int  not null
);

create table axis (
    id          text primary key,
    topic_id    text not null references topic(id),
    name        text not null,
    pole_a      text not null,              -- value -1
    pole_b      text not null,              -- value +1
    anchors     jsonb not null,             -- 5 labels for -1, -0.5, 0, +0.5, +1
    version     int  not null,
    position    int  not null,
    check (jsonb_array_length(anchors) = 5)
);

-- ------------------------------------------------------- people and races

create table person (
    id            bigint generated always as identity primary key,
    full_name     text not null,
    first_name    text,
    last_name     text not null,
    suffix        text,
    birth_date    date,
    photo_url     text,
    photo_license text,
    created_at    timestamptz not null default now()
);
create index person_last_name_trgm on person using gin (last_name gin_trgm_ops);

-- One row per identifier a person has in an outside system. A person can have
-- several FEC ids (one per office they have run for).
create table person_external_id (
    person_id   bigint not null references person(id) on delete cascade,
    scheme      text not null check (scheme in
                  ('fec', 'bioguide', 'wikidata', 'govtrack', 'icpsr', 'lis',
                   'open_states', 'votesmart', 'ballotpedia')),
    value       text not null,
    primary key (scheme, value)
);
create index person_external_id_person on person_external_id (person_id);

create table office_term (
    id          bigint generated always as identity primary key,
    person_id   bigint not null references person(id) on delete cascade,
    office      text not null check (office in
                  ('us_senate', 'us_house', 'governor', 'state_senate',
                   'state_house', 'other')),
    state       text not null,
    district    text,
    party       text,
    start_date  date not null,
    end_date    date,
    source      text not null,
    unique (person_id, office, start_date)
);

-- A seat in a cycle, with the rules its state uses to fill it.
create table race (
    id                        bigint generated always as identity primary key,
    cycle                     int  not null,
    office                    text not null check (office in ('us_senate', 'us_house')),
    state                     text not null,
    district                  text,
    seat_class                int,
    is_special                boolean not null default false,
    name                      text not null,
    primary_type              text not null check (primary_type in
                                ('partisan', 'top_two', 'top_four')),
    primary_method            text not null check (primary_method in
                                ('plurality', 'majority_runoff', 'ranked_choice')),
    primary_runoff_threshold  numeric,      -- share needed to avoid a runoff
    general_method            text not null check (general_method in
                                ('plurality', 'majority_runoff', 'ranked_choice')),
    rules_verified            boolean not null default false,
    unique nulls not distinct (cycle, office, state, district, is_special)
);

-- One stage of a race. Runoff contests are created only when they happened.
create table contest (
    id          bigint generated always as identity primary key,
    race_id     bigint not null references race(id) on delete cascade,
    stage       text not null check (stage in
                  ('primary', 'primary_runoff', 'general', 'general_runoff')),
    party       text,                       -- set for partisan primaries
    method      text not null check (method in
                  ('plurality', 'majority_runoff', 'ranked_choice')),
    held_on     date,
    date_source text,
    status      text not null default 'unknown' check (status in
                  ('unknown', 'upcoming', 'counting', 'final')),
    unique nulls not distinct (race_id, stage, party)
);

-- Everyone who filed to run in a race. Filing is not the same as being on a
-- ballot: candidacy (below) is the ballot-level record.
create table race_candidate (
    id                bigint generated always as identity primary key,
    race_id           bigint not null references race(id) on delete cascade,
    person_id         bigint not null references person(id) on delete cascade,
    party_code        text,
    fec_candidate_id  text,
    incumbency        text check (incumbency in ('incumbent', 'challenger', 'open_seat')),
    receipts          numeric,
    disbursements     numeric,
    finance_as_of     date,
    is_active         boolean not null default false,   -- met the activity bar
    unique (race_id, person_id)
);

-- A person on the ballot in one contest, with the result.
create table candidacy (
    id          bigint generated always as identity primary key,
    contest_id  bigint not null references contest(id) on delete cascade,
    person_id   bigint not null references person(id) on delete cascade,
    party_code  text,
    ballot_name text,
    votes       bigint,
    vote_share  numeric,
    outcome     text check (outcome in ('won', 'lost', 'advanced', 'withdrew')),
    unique (contest_id, person_id)
);

-- ------------------------------------------------------------ raw material

create table source_document (
    id            bigint generated always as identity primary key,
    person_id     bigint references person(id) on delete cascade,
    kind          text not null check (kind in
                    ('campaign_site', 'press_release', 'floor_statement',
                     'interview', 'debate', 'bill_summary', 'other')),
    url           text not null,
    archived_url  text,
    published_on  date,
    fetched_at    timestamptz not null default now(),
    content_hash  text not null,
    body          text not null,
    unique (url, content_hash)
);

-- The embedding column is added by a later migration, where pgvector exists.
create table passage (
    id            bigint generated always as identity primary key,
    document_id   bigint not null references source_document(id) on delete cascade,
    position      int  not null,
    body          text not null,
    unique (document_id, position)
);

create table bill (
    id            bigint generated always as identity primary key,
    jurisdiction  text not null,            -- 'us' or a state code
    session       text not null,            -- congress number or state session
    number        text not null,            -- e.g. 's1234', 'hr1'
    title         text not null,
    summary       text,
    introduced_on date,
    source_url    text,
    unique (jurisdiction, session, number)
);

create table bill_sponsor (
    bill_id     bigint not null references bill(id) on delete cascade,
    person_id   bigint not null references person(id) on delete cascade,
    role        text not null check (role in ('sponsor', 'cosponsor')),
    primary key (bill_id, person_id)
);

-- A bill split into its parts. role says how central a part is to the bill.
create table bill_provision (
    id          bigint generated always as identity primary key,
    bill_id     bigint not null references bill(id) on delete cascade,
    position    int  not null,
    summary     text not null,
    role        text not null check (role in ('main_purpose', 'major_part', 'rider')),
    unique (bill_id, position)
);

-- What a yes on a provision means for an axis.
create table provision_axis_label (
    provision_id      bigint not null references bill_provision(id) on delete cascade,
    axis_id           text not null references axis(id),
    value             numeric not null check (value between -1 and 1),
    confidence        numeric not null check (confidence between 0 and 1),
    runs_agree        boolean not null,     -- the two labelling runs matched
    extractor_version text not null,
    primary key (provision_id, axis_id)
);

create table roll_call (
    id              bigint generated always as identity primary key,
    chamber         text not null,          -- 'us_senate', 'us_house', state chamber
    session         text not null,
    number          int  not null,
    held_on         date not null,
    bill_id         bigint references bill(id),
    question        text not null,
    vote_type       text not null check (vote_type in
                      ('amendment', 'passage', 'cloture', 'nomination',
                       'procedural', 'other')),
    alternative     text,                   -- what the vote was against
    is_must_pass    boolean not null default false,
    yeas            int,
    nays            int,
    party_split     jsonb,                  -- {"DEM": {"yea": 40, "nay": 7}, ...}
    result          text,
    source_url      text,
    unique (chamber, session, number)
);

create table vote_cast (
    roll_call_id  bigint not null references roll_call(id) on delete cascade,
    person_id     bigint not null references person(id) on delete cascade,
    vote          text not null check (vote in ('yea', 'nay', 'present', 'absent')),
    broke_with_party boolean,
    primary key (roll_call_id, person_id)
);

-- ----------------------------------------------------------------- derived

-- One scored item. Every number on the site is a function of these rows.
create table evidence (
    id                bigint generated always as identity primary key,
    person_id         bigint not null references person(id) on delete cascade,
    axis_id           text not null references axis(id),
    axis_version      int  not null,
    kind              text not null check (kind in ('record', 'stated')),
    source_type       text not null check (source_type in
                        ('vote', 'sponsorship', 'cosponsorship', 'passage')),
    -- exactly one of these points at where the evidence came from
    roll_call_id      bigint references roll_call(id) on delete cascade,
    bill_id           bigint references bill(id) on delete cascade,
    passage_id        bigint references passage(id) on delete cascade,
    value             numeric not null check (value between -1 and 1),
    -- how a vote was read; null for non-votes
    reading           text check (reading in
                        ('supported', 'opposed_substance', 'opposed_not_far_enough',
                         'opposed_unrelated', 'opposed_process', 'default')),
    scored            boolean not null default true,  -- false: shown, not counted
    quote             text,                 -- verified word-for-word excerpt
    explanation_passage_id bigint references passage(id),
    confidence        numeric not null check (confidence between 0 and 1),
    specificity       numeric not null default 1 check (specificity between 0 and 1),
    type_weight       numeric not null default 1,
    dated             date,
    extractor_version text not null,
    created_at        timestamptz not null default now(),
    check (num_nonnulls(roll_call_id, bill_id, passage_id) = 1)
);
create index evidence_person_axis on evidence (person_id, axis_id, kind);

create table position (
    person_id       bigint not null references person(id) on delete cascade,
    axis_id         text not null references axis(id),
    axis_version    int  not null,
    kind            text not null check (kind in ('record', 'stated')),
    value           numeric not null check (value between -1 and 1),
    confidence      numeric not null check (confidence between 0 and 1),
    spread          numeric not null,
    evidence_count  int not null,
    is_mixed        boolean not null default false,
    shifted_from    numeric,                -- older value, when the position moved
    computed_at     timestamptz not null default now(),
    primary key (person_id, axis_id, kind)
);

create table review_item (
    id          bigint generated always as identity primary key,
    kind        text not null check (kind in
                  ('identity_match', 'possible_duplicate', 'label_disagreement',
                   'evidence_sample', 'flagged_vote', 'correction_report')),
    subject     jsonb not null,             -- ids of the rows in question
    reason      text not null,
    status      text not null default 'open' check (status in
                  ('open', 'approved', 'corrected', 'rejected')),
    resolution  jsonb,
    created_at  timestamptz not null default now(),
    resolved_at timestamptz
);
create unique index review_item_open on review_item (kind, subject) where status = 'open';

-- ----------------------------------------------------------- election night

-- Append-only. The latest row per (contest, area, person) is the current count.
create table result_snapshot (
    id            bigint generated always as identity primary key,
    contest_id    bigint not null references contest(id) on delete cascade,
    reported_at   timestamptz not null,
    area          text not null,            -- 'state' or a county code
    round         int not null default 1,   -- ranked-choice round
    person_id     bigint references person(id),
    votes         bigint not null,
    expected_share_counted numeric,
    source        text not null
);
create index result_snapshot_contest_time on result_snapshot (contest_id, reported_at);

create table projection (
    id          bigint generated always as identity primary key,
    contest_id  bigint not null references contest(id) on delete cascade,
    outlet      text not null,
    person_id   bigint not null references person(id),
    called_at   timestamptz not null,
    source_url  text not null,
    unique (contest_id, outlet)
);

-- ------------------------------------------------------------- bookkeeping

create table pipeline_run (
    id          bigint generated always as identity primary key,
    stage       text not null,
    started_at  timestamptz not null default now(),
    finished_at timestamptz,
    summary     jsonb
);
