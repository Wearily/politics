-- Congress reuses bill numbers: a chamber passes one bill, and the other
-- replaces its text with another. The files keep only the last title and
-- summary, so what an earlier vote was about is kept with that vote.
alter table roll_call add column as_voted jsonb;       -- {"title", "summary", "different": bool}
-- The same for the people who introduced it.
alter table bill add column as_introduced jsonb;       -- {"title", "different": bool}
