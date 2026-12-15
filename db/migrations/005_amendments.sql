-- What each amendment was. A vote on an amendment is about the amendment,
-- not the whole bill, so its purpose and author are stored and linked to the
-- roll call that decided it.
create table amendment (
    id              bigint generated always as identity primary key,
    bill_id         bigint not null references bill(id) on delete cascade,
    kind            text not null,              -- HAMDT, SAMDT
    number          text not null,
    purpose         text,
    sponsor_name    text,
    sponsor_person  bigint references person(id) on delete set null,
    unique (bill_id, kind, number)
);

alter table roll_call add column amendment_id bigint references amendment(id) on delete set null;
create index roll_call_amendment on roll_call (amendment_id);
