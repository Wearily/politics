-- What a person does or did for a living, besides the offices on file.
alter table person add column if not exists occupations jsonb;      -- from Wikidata, e.g. ["lawyer", "rancher"]
alter table person add column if not exists role_note text;         -- as a field list describes them: "Governor of Kentucky (2019–present)"
