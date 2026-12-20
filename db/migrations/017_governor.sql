-- State offices. A governor's race has no FEC filers: its candidates come
-- from the ballots, so a person can be known by a ballot line alone.
alter table race drop constraint race_office_check;
alter table race add constraint race_office_check
    check (office in ('us_senate', 'us_house', 'us_president', 'governor'));
alter table person_external_id drop constraint person_external_id_scheme_check;
alter table person_external_id add constraint person_external_id_scheme_check
    check (scheme in ('fec', 'bioguide', 'wikidata', 'govtrack', 'icpsr', 'lis',
                      'open_states', 'votesmart', 'ballotpedia', 'wikipedia', 'ballot'));
