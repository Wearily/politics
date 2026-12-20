-- A part-by-part account of a bill written for readers of the votes list,
-- for a bill the scoring reader has not read. It places nobody on any scale.
alter table bill add column if not exists plain_reading jsonb;
