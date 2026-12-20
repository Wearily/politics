-- An automatic cross-check of each race's written rules. This is not the
-- check rules_verified records (a person reading the state election office's
-- own pages); it is weaker, and is kept apart so the site can say which one
-- a race has had.
alter table race
    add column if not exists rules_check       text check (rules_check in ('agrees', 'differs')),
                                                     -- null: nothing to compare the rules with yet
    add column if not exists rules_check_basis text check (rules_check_basis in ('calendar', 'count', 'calendar and count')),
                                                     -- what the rules were compared with: the FEC calendar,
                                                     -- the count in our loaded results, or both
    add column if not exists rules_check_note  text; -- what was compared, and what differs
