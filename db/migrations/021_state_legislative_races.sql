-- State legislative elections: a race for one district of a state senate or
-- state house. Candidates come from the ballots, as a governor's do.
alter table race drop constraint race_office_check;
alter table race add constraint race_office_check
    check (office in ('us_senate', 'us_house', 'us_president', 'governor', 'state_senate', 'state_house'));
