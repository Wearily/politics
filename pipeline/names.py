"""Turn FEC-style names ("TUBERVILLE, THOMAS H MR.") into usable parts."""

import re
import unicodedata
from dataclasses import dataclass

SUFFIXES = {"JR": "Jr.", "SR": "Sr.", "II": "II", "III": "III", "IV": "IV", "V": "V"}
TITLES = {"MR", "MRS", "MS", "MISS", "DR", "HON", "REV", "SEN", "REP", "GOV", "MD", "PHD", "ESQ", "LLM", "JD", "CPA"}


@dataclass(frozen=True)
class ParsedName:
    first: str
    last: str
    suffix: str | None

    @property
    def full(self) -> str:
        parts = [self.first, self.last]
        if self.suffix:
            parts.append(self.suffix)
        return " ".join(p for p in parts if p)


def _cap(word: str) -> str:
    """Capitalise one word, handling Mc-, O'- and hyphenated names."""
    if "-" in word:
        return "-".join(_cap(w) for w in word.split("-"))
    if "'" in word:
        return "'".join(_cap(w) for w in word.split("'"))
    if "." in word:                                    # initials: R.O. stays upper
        return word.upper()
    lower = word.lower()
    if lower.startswith("mc") and len(lower) > 3:
        return "Mc" + lower[2:].capitalize()
    return lower.capitalize()


def _token_key(token: str) -> str:
    return token.replace(".", "").replace(",", "").upper()


def parse_fec_name(raw: str) -> ParsedName:
    """Parse "LAST, FIRST MIDDLE SUFFIX TITLE". Falls back to treating the
    final word as the last name when there is no comma."""
    raw = re.sub(r"\([^)]*\)|\"[^\"]*\"", " ", raw)     # drop (NICKNAME) and "NICKNAME"
    raw = " ".join(raw.split())
    if "," in raw:
        last_part, _, rest = raw.partition(",")
    else:
        head, _, last_part = raw.rpartition(" ")
        rest = head

    suffix = None
    given = []
    for token in rest.replace(",", " ").split():
        key = _token_key(token)
        if key in SUFFIXES:
            suffix = SUFFIXES[key]
        elif key in TITLES:
            continue
        else:
            given.append(token)

    last_tokens = []
    for token in last_part.split():
        key = _token_key(token)
        if key in SUFFIXES:
            suffix = SUFFIXES[key]
        else:
            last_tokens.append(token)

    first = " ".join(_cap(t) if len(_token_key(t)) > 1 else _token_key(t) for t in given)
    last = " ".join(_cap(t) for t in last_tokens)
    return ParsedName(first=first, last=last, suffix=suffix)


def match_key(first: str, last: str) -> str:
    """A loose key for spotting the same person under two filings: last name
    plus the first given name, without accents, case or punctuation."""

    def clean(text: str) -> str:
        text = unicodedata.normalize("NFKD", text)
        text = "".join(c for c in text if not unicodedata.combining(c))
        return re.sub(r"[^a-z ]", "", text.lower()).strip()

    first_word = clean(first).split(" ")[0] if clean(first) else ""
    return f"{clean(last).replace(' ', '')}|{first_word}"


# Short forms mapped to one spelling, so "Mike" and "Michael" compare equal.
NICKNAMES = {
    "mike": "michael", "dan": "daniel", "danny": "daniel", "tom": "thomas", "bill": "william",
    "bob": "robert", "rob": "robert", "jim": "james", "joe": "joseph", "chris": "christopher",
    "ed": "edward", "dick": "richard", "rick": "richard", "rich": "richard", "ben": "benjamin",
    "steve": "steven", "stephen": "steven", "tim": "timothy", "pat": "patrick", "dave": "david",
    "matt": "matthew", "greg": "gregory", "jeff": "jeffrey", "ken": "kenneth", "ron": "ronald",
    "don": "donald", "andy": "andrew", "tony": "anthony", "nick": "nicholas", "josh": "joshua",
    "sam": "samuel", "pete": "peter", "liz": "elizabeth", "beth": "elizabeth", "kathy": "katherine",
    "kate": "katherine", "sue": "susan", "debbie": "deborah", "cindy": "cynthia", "chuck": "charles",
    "charlie": "charles", "larry": "lawrence", "jerry": "gerald", "jack": "john", "will": "william",
    "angie": "angela", "alex": "alexander", "peggy": "margaret", "jeff": "jeffrey", "jeffery": "jeffrey",
    "zach": "zachary", "russ": "russell", "debb": "deborah", "brad": "bradley",
}


def name_tokens(*parts: str) -> set[str]:
    """Every word of a name, lower-case, without accents or punctuation, with
    short forms replaced by their long form and single initials dropped."""
    tokens = set()
    for part in parts:
        text = unicodedata.normalize("NFKD", part or "")
        text = "".join(c for c in text if not unicodedata.combining(c)).lower()
        for word in re.sub(r"[^a-z ]", " ", text).split():
            if len(word) > 1:
                tokens.add(NICKNAMES.get(word, word))
    return tokens
