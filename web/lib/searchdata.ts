// The two files the search reads, fetched once however many boxes ask.
import { at } from "./base";
import type { Places } from "./find";
import type { Row } from "./people";

const once = <T,>(file: string) => {
  let asked: Promise<T> | null = null;
  return () => (asked ??= fetch(at(file)).then((r) => { if (!r.ok) throw new Error(file); return r.json() as Promise<T>; })
    .catch((error) => { asked = null; throw error; }));
};
export const loadPeople = once<Row[]>("/data/search.json");
export const loadPlaces = once<Places>("/maps/places.json");
