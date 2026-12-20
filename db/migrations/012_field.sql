-- People who have said they are running, or may run, before they register
-- with the FEC. The status is their own action or statement, with a source.
alter table race_candidate add column if not exists status text
    check (status in ('declared', 'exploring', 'interested'));
alter table race_candidate add column if not exists status_source text;

-- Someone with no FEC id yet is known by their Wikipedia article.
alter table person_external_id drop constraint person_external_id_scheme_check;
alter table person_external_id add constraint person_external_id_scheme_check
    check (scheme in ('fec', 'bioguide', 'wikidata', 'govtrack', 'icpsr', 'lis',
                      'open_states', 'votesmart', 'ballotpedia', 'wikipedia'));
