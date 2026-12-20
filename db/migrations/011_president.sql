-- The presidency: one national race, decided by the Electoral College.
alter table race drop constraint race_office_check;
alter table race add constraint race_office_check check (office in ('us_senate', 'us_house', 'us_president'));
alter table race drop constraint race_general_method_check;
alter table race add constraint race_general_method_check
    check (general_method in ('plurality', 'majority_runoff', 'ranked_choice', 'electoral_college'));
alter table contest drop constraint contest_method_check;
alter table contest add constraint contest_method_check
    check (method in ('plurality', 'majority_runoff', 'ranked_choice', 'electoral_college'));
