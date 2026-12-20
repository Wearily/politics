-- Pages are built person by person; without this each one scans every vote cast.
create index if not exists vote_cast_person on vote_cast (person_id);
