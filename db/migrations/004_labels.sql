-- Which labelling version has read each bill, and what kind of bill it found.
alter table bill
    add column label_kind    text check (label_kind in ('focused', 'package', 'not_policy')),
    add column labelled_with text;
