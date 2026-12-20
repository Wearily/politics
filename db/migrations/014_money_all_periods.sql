-- A campaign's money is everything raised for that election, which for a
-- Senate seat spans three of the FEC's two-year periods. The FEC's summary of
-- an earlier period gives individual donations as one figure, not split by size.
alter table finance_summary add column if not exists individual_earlier numeric not null default 0;
alter table finance_summary add column if not exists since_year integer;
