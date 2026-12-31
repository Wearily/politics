-- Finding a bill's votes and the evidence from it, without reading every row.
create index if not exists roll_call_bill on roll_call (bill_id);
create index if not exists evidence_bill on evidence (bill_id) where bill_id is not null;
