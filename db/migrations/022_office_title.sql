-- Offices beyond Congress, governor and the state legislatures (secretary of
-- state, attorney general, mayor, judge...) are stored with office = 'other'
-- and their name here, written without the state where the state is implied:
-- "Secretary of State", "Mayor of Detroit".
alter table office_term add column if not exists title text;
