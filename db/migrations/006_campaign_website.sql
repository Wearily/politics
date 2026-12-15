-- A candidate's campaign site, as registered with the FEC. Kept apart from
-- person.website, which for a sitting member is their government office site:
-- the campaign site is where a candidate says what they stand for.
alter table person add column campaign_website text;
alter table race_candidate add column committee_id text;
