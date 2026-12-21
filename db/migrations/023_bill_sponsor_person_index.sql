-- Publishing asks, person by person, which bills they sponsored.
create index if not exists bill_sponsor_person on bill_sponsor (person_id);
