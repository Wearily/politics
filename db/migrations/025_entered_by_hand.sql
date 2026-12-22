-- Candidates added in data/corrections.yaml are known by that entry until a
-- source lists them.
alter table person_external_id drop constraint person_external_id_scheme_check;
alter table person_external_id add constraint person_external_id_scheme_check check (scheme in
  ('fec', 'bioguide', 'wikidata', 'govtrack', 'icpsr', 'lis', 'open_states', 'votesmart', 'ballotpedia', 'wikipedia', 'ballot', 'by_hand'));
