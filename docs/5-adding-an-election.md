# Running an election, and adding the next one

The aim: covering a new election should be a matter of writing one file and
running one command, and keeping it current should need no one at the
keyboard. A model is paid to read each bill once, ever. Everything else is
ordinary code that gives the same answer every time it is run.

## The one command

    python -m pipeline run                       # the 2026 Senate, from whatever is cached
    python -m pipeline run --refresh             # download every source again first
    python -m pipeline run --election us-house-2026
    python -m pipeline status                    # when each stage last worked; what waits on a person
    python -m pipeline check                     # would this be published as it stands?

`run` works on an empty database and on a full one. Run it twice and the
second run changes nothing. From an empty database it rebuilds the whole 2026
Senate (620 filers, 255,000 votes, 1,799 positions, results, money, polls) in
about a minute and a half from cached downloads, and the files it publishes
match the working database's. This is tested by doing it: see "How this was
checked" below.

The stages, in order:

| Stage | What it does | Source |
|---|---|---|
| roster | races from the election file; candidates | FEC registrations |
| field | for a seat years ahead: who holds it, whether they are running, who has announced | the national overview page named in the election file |
| identity | replays reviewers' "same person?" decisions | `data/judgments/identity.yaml` |
| calendar | primary and runoff dates | FEC election calendar |
| enrich | everyday names, photos, birth dates | Wikidata |
| votes | every roll call, and how each member voted | Voteview |
| committees | who sits on which committee of Congress now | congress-legislators |
| bills | titles, official summaries, sponsors | govinfo |
| readings | replays saved readings of bills | `data/judgments/bill_readings/` |
| governors | bills each governor signed or vetoed | the state files already on disk |
| score-record | votes, signatures and vetoes on read bills become record positions | arithmetic |
| stated | replays saved quotes as stated positions | `data/judgments/stated/` |
| wiki-results | results, withdrawals, campaign sites | each race's Wikipedia page |
| enrich-linked | photos for people those pages linked | Wikidata |
| money, donors | where the money came from | FEC bulk files |
| polls | polls and trackers' averages | each race's Wikipedia page |
| check | refuses to publish data that looks wrong | the database, and the live site's files |
| publish | writes the files the site reads | |

Two jobs sit outside `run`, because they wait on something:

- `python -m pipeline statehouse --state next` fetches state votes for the
  states not loaded yet, until the day's Open States requests run out.
- `python -m pipeline speeches export --office us_senate` and `speeches save` read
  what members of Congress said on the floor since January 2025. The readers are
  not told who is speaking. Give each `passages-NN.txt` to one reader with
  `guide-plain.txt` and another with `guide-flipped.txt`; answers go in
  `answers-plain-NN.jsonl` and `answers-flipped-NN.jsonl`.
- `python -m pipeline campaign-sites export` and `campaign-sites save` do the same
  with the issue pages of candidates' own sites. `campaign-sites hosts` lists the
  sites that would be opened, for a network that needs them allowed first.
- `python -m pipeline articles export` and `articles save` read reported
  positions for people with no voting record. A reader fills in the
  worksheets in between.

Useful switches: `--only a,b`, `--skip a,b`, `--from stage`, and
`--max-age 12` (skip a download stage that worked in the last 12 hours).

### When something goes wrong

- A stage that reads a flaky source (calendar, enrich, wiki-results, money,
  donors, polls) can fail without stopping the run. The failure is recorded,
  what it loaded last time stays in place, and `status` shows
  `LAST RUN FAILED` with the reason until it works again. If such a stage has
  never worked for this election, there is no earlier data to fall back on and
  nothing is published.
- A failure anywhere else stops the run before anything is published.
- The checks compare what is about to be published with what is on the site
  now. If races, candidates, people with positions, photos or donor details
  fall by more than a quarter, nothing is published. This is what catches a
  download that came back half empty. (It caught a real one while this was
  being built: a rate-limited Wikidata lookup that silently dropped 28
  photos.)
- The command exits with an error when a core stage failed or the checks
  blocked publishing, so a scheduled job shows red.

## What a model is used for, and why only once

Two things in this project need judgment: reading what a bill does, and
reading where a quote puts someone on a scale. Both are saved as files the
moment they are made:

    data/judgments/
      bill_readings/us-118.jsonl     both readings of each bill, one line a bill
      stated/*.json                  quotes placed on scales
      pages/                         the pages those quotes are on, word for word
      identity.yaml                  reviewers' decisions on who is who

- A bill is keyed by its number (`us/118/hr2`) and by a fingerprint of the
  exact title and summary that were read. A later run finds the saved reading
  and makes no model call. If Congress revises the summary, the fingerprint no
  longer matches and the bill waits to be read again. If the instructions to
  the model change (`EXTRACTOR_VERSION`), every bill does.
- A reading applies to **everyone who voted on that bill**. Adding Michigan's
  13 House races placed 12 more members on 353 scales without a single new
  model call, because the bills they voted on had already been read.
- People are keyed by FEC id, never by a database row number.
- `python -m pipeline run --label 50` has the model read up to 50 bills not
  read before, saves them, and carries on. `status` says how many are waiting.
  Nothing else in `run` costs money.

Every reading on file today was made in a trial inside a working session and
is marked `"trial": true`; a production run will read those bills again.

A candidate's page address (`/candidate/343`) must never change, so
`data/person_numbers.json` records the number each FEC id was given. A rebuild
hands out the same numbers; only someone new gets a new one.

## Adding an election

1. **Write the file.** Copy one in `data/elections/`. It names the office, the
   cycle, the general election date, and each seat with its state's rules
   (primary type, how a primary and a general are decided, any runoff
   threshold). Mark a race `verified: true` only after checking the rules
   against the state's election office. A file with a mistake in it (an
   unknown rule, a missing district, a seat listed twice) is refused before
   anything runs, with the reason.
2. **Run it.** `python -m pipeline run --election <name>`.
3. **Answer what it asks.** `python -m pipeline review list` shows the
   candidates who may be a former member of Congress under another FEC id,
   and pairs of records that may be one person. Each answer is saved
   (`data/judgments/identity.yaml` and `same_person.yaml`) and never asked
   again.
4. **Read the new bills**, if the new candidates voted on bills nobody has
   read: `python -m pipeline run --election <name> --label N`.

For another Senate cycle that is all of it: copy `us-senate-2026.yaml`, change
the year and the seats.

### What is tied to the Senate today

`python -m pipeline elections` lists, for each file, the stages not yet built
for its office. For the House those are:

| Stage | Why | What it needs |
|---|---|---|
| polls | no reader for House polls yet | a reader for the per-state page's poll tables |
| calendar | the FEC calendar is requested for the Senate | pass the office through; until then House pages show only the general date |

House results are read from each state's one Wikipedia page, cut up by its
"District N" headings (`wikipedia.district_sections`). Race addresses are by
seat: `/race/mi` for a Senate seat, `/race/mi-07` for a district, `/race/wy-al`
where the state is one district. `python -m pipeline publish` writes every
office the site draws in one go, and `python -m pipeline results publish`
writes the counts.

District maps and the place list behind the search are built separately,
because they change only when lines are redrawn:

    python tools/build_maps.py            # needs `npm install` in web/ and `pip install shapely`
    python tools/build_maps.py --only legislatures --refresh    # state legislative districts alone

For another Congress, change `LINES` and `DISTRICT_FIELD` at the top of that
file; for state legislatures, `SEATS`. `npm test` in `web/` fails if a member or
an election has a district its map does not.

### A field before the FEC's list

Most presidential candidates are known long before they register. An election
file may name pages to read a field from (`field:` in
`us-president-2028.yaml`): Wikipedia's lists of who has declared, formed an
exploratory committee, or said in public they are interested. Each becomes a
status on the race page with a link to the page. "Speculated by the media" is
never read. Each name is tied to the person already on file where there is
one (a member of Congress by the article named in the legislators file), so a
senator who runs keeps one page with their votes on it. The `field` stage does
this; `leave_out` in the file drops someone, with the reason written beside it.

### Plain summaries of bills

A vote shows what its bill does part by part: main purpose, other large
parts, and riders. Where the scoring reader has read the bill, its own
account is shown. For other bills, `data/judgments/bill_summaries/` holds a
summary-only reading (kind and provisions, no scales), replayed on every run
and dropped if the bill's official summary changes. A summary made from only
the first part of a very long official summary is marked `cut_short` and the
page says so.

### An issue for one race

A race can have up to three issues of its own, added by a reviewer or the AI
reader. The format, the rules for adding one and what the checks enforce are
in `data/race_issues/README.md`; `python -m pipeline race-issues` loads them.

### One person, one page

A person's page lists every race they are in (`races` in their file). Three
things keep one person from becoming two when they run for different offices:

- Anyone who has served in Congress is matched through the list of every FEC
  number they have held, House, Senate or presidential.
- Two registrations for different seats that share a campaign committee and a
  last name are joined (`roster.link_by_committee`).
- `python -m pipeline same-person` (a stage of every run) compares everyone
  who shares a name. It joins two records when the state, the party and how
  rare the name is leave little doubt, keeps them apart when they stood
  against each other or on two ballots the same day, and sends the rest to a
  reviewer. `--dry` shows what it would do.

The later record is folded into the earlier. Its page number is kept in
`data/person_numbers.json` as `merged:<old number>`, and the build puts a page
at the old address that sends people to the new one.

Some state sites file portraits by seat, not by person, so an old address
later shows someone else or a seal. `statehouse.drop_old_seat_photos` drops a
photo of a seat the person no longer holds.

The roster, identity, enrich, votes, bills, readings, positions, money and
donors stages already work for any office the FEC registers candidates for.

A new **kind** of office (governor, state legislature) needs an entry in
`OFFICES` in `pipeline/elections.py` and its own sources: the FEC does not
register state candidates, and Voteview does not carry state legislatures'
votes. The stages after the sources (readings, positions, checks, publishing)
do not care where the votes came from.

## Keeping it current

See [7-keeping-data-current.md](7-keeping-data-current.md).

## How this was checked

- An empty database, then `python -m pipeline run`: every stage passed, and
  the published files matched the working database's except three campaign
  site addresses that differ by a trailing slash (the working database had
  them from an FEC lookup that is not part of `run`).
- Getting there found and fixed five things that made two runs differ: saved
  judgments keyed by row number; candidates' page numbers changing on a
  rebuild; evidence, positions and polls listed in whatever order the database
  returned them; which of two equally central provisions spoke for a bill; and
  a second pass needed to fetch photos for people linked late.
- `python -m pipeline run --election us-house-2026` on the same database:
  13 races, 131 filers, 13 matched to members of Congress.
- `python -m pipeline run --refresh` on that database: every source was
  downloaded again and the checks passed. Two sources were busy: the FEC
  calendar's shared key (the stage fell back to its saved copy) and Wikipedia,
  which answered slowly enough that 35 race pages took 21 minutes from this
  network. When Wikipedia stays busy three pages running, the run stops asking
  and uses the saved pages, and lists them under `pages_not_refreshed`.
- `tests/test_repeatable.py` covers election files, the saved-judgment rules,
  the stage order and the publishing checks, and validates every saved reading
  and quote in the repository.

## Offices with no FEC filings (governors)

A governor's race has no federal registration to build a roster from. Its
election file (`data/elections/us-governor-2026.yaml`) lists the states, and
the `ballot-roster` stage takes the candidates from the ballots themselves:
everyone with at least 1% in a primary or general on the race's Wikipedia
page, with the governor's name taken from a ticket. A person who is already on
file (a senator running for governor) keeps their one page. State campaign
money is not loaded: each state publishes it differently.

## State legislatures

    python -m pipeline statehouse --state mi [--refresh] [--members-only]
    python -m pipeline publish

`data/legislatures.yaml` lists all fifty states and what each calls its
chambers. `--state all --members-only` loads everyone sitting now from the
free people files. Votes are loaded a state at a time: the session is the one
named in the file, or else the state's newest, asked of Open States once.
A member already in a race is matched by Wikipedia article, or by name and
party within the state, and never to a sitting member of Congress. Members come from the Open States people file,
bills, sponsors and roll calls from the Open States API (cached page by page;
`--refresh` asks again only for the newest page onward). The API key is set
as a network secret on the environment, not in this code. The free key allows
about 250 requests a day at 20 bills each, so the first load of a large state
takes two or three daily runs; each run keeps what arrived and carries on, and
the page says the session is still loading until the whole of it is held.

A member's page shows the seat, their votes and the bills they introduced.
State votes are not read into positions: state bills come with no official
summary, so there is nothing yet for a reader to work from.

## State legislative elections

    python -m pipeline run --election state-senate-2026 --only roster,ballot-roster,wiki-results
    python -m pipeline run --election state-house-2026 --only roster,ballot-roster,wiki-results
    python -m pipeline publish && python -m pipeline results publish

A race for one district of a state senate or state house. The offices are
`state_senate` and `state_house`; one election file covers one chamber in
every state it lists (`data/elections/state-senate-2026.yaml`,
`state-house-2026.yaml`). **Adding a state is one line in each file:**

    states:
      MI: {districts: 38}
      XX: {districts: [1, 3, 5], page: "2026 Xx State Senate election", primary_type: top_two}

`districts` is a count (1 to N) or a list where only some seats were up.
Anything else on the line is that state's rule for all its districts. `page`
`seats` is how many members a district elects at once, when that is more than
one: `seats: 2` for all of them, or `seats: {default: 3, "1A": 1}`. `positions: 2`
is for a state that holds separate elections inside each district
(Washington's Position 1 and Position 2): each gets a race of its own
(`/race/wa-hd-012-p1`). `page`
is needed only when Wikipedia's page is not called "<year> <chamber's name in
`data/legislatures.yaml`> election". The file is expanded into one race per
district when it is loaded.

- **Addresses.** `/race/mi-sd-021` for Senate district 21, `/race/mi-hd-077`
  for House district 77. The district is stored as three digits.
- **Roster and results** come from the chamber's one Wikipedia page, cut up by
  its "District N" headings at whatever depth (`state_races.sections`). A
  table is placed by its own title first ("Republican primary results"), then
  by the heading it is under; a district listed under a "Special election"
  heading is another election and is not read. Lettered districts (Minnesota's
  House, "1A") are listed as strings and stored lower-case (`mn-hd-1a`).
  Tables that are not election boxes are rewritten into them first: Nevada's
  `{{Election table}}` wikitables, and Minnesota's one-table Senate list
  (`wikipedia.election_tables`, `wikipedia.results_wikitable`), as are one box
  holding both parties' primaries (`split_by_party`) and a top-two primary
  stacked on its general (`open_primaries`). A district with no general
  election table takes the count from its summary box (`with_summary_count`).
  A winner row
  with its votes left blank counts as an unopposed win only when it is the
  table's only candidate. Everyone with at least 1% in a
  primary or the general is on the roster. The FEC stages, the FEC calendar,
  money and polls are marked unsupported; primary dates are the state's dates
  for Congress.
- **One person, one page.** A candidate is tied to a sitting legislator by the
  Wikipedia article the table links (on file from Open States); failing that
  by this very seat with the same name and party; failing that by exactly the
  same full name and party when one sitting member of the state's legislature
  has it (a representative running for the senate). A name alone, or a line
  with no party, never joins two people. Everyone else is keyed by their
  ballot line (`2026/mi-hd-077/Name`), so a later run finds them again. Run
  `python -m pipeline statehouse --state xx --members-only` first so the
  sitting members are on file.
- **Publishing.** Each race gets `race/<id>.json` and `results/<id>.json`
  like any other. There are thousands of these seats, so they are left out of
  `races.json`; `legislature/<st>.json` lists them per chamber (`races`) and
  gives each sitting member the `race` for their seat.

Not built: state campaign money, and special elections for a state seat. A state
whose page has no "District N" headings, or puts its results in plain tables
rather than election boxes, loads nothing and is reported under
`pages_missing` or `races_without_ballots`.

## Photos

In order: Wikidata's picture of the person; the picture beside their name in
the race page's summary box; the picture at the top of their Wikipedia
article; for state legislators, the legislature's own portrait. Someone with
none of these gets their initials.

## Election dates

    python -m pipeline run --election us-house-2026 --only calendar

The `calendar` stage reads the FEC's election calendar for the Senate and for
the House (the House's covers every state) and always does the whole cycle,
whichever election it is started for. It dates each primary and general
contest, records a state's scheduled runoff dates on the race, and dates a
runoff contest once the results have created one. Special elections, events
for one party and, in a state with several districts, events the FEC wrote
for a single district are kept in `election_calendar` and set no date.

A governor's race has no FEC calendar. It takes the state's dates for
Congress: the Senate race's where there is one, otherwise the House races'
when they agree. The date's source then reads "same day as the state's
primary for Congress".

Every page of the calendar is saved under `.cache/` and read from there until
`--refresh`. Without `FEC_API_KEY` the shared public key is used (40 calls an
hour for everyone). A refusal falls back on the saved copy; with no saved
copy the stage waits five minutes and asks again, three times at most, and
gives up at once when the FEC asks for longer than that.
`FEC_CALENDAR_WAIT_MINUTES` raises how long it may wait in total.

## The automatic rule check

A race's rules are written by hand in its election file. `verified: true`
(`race.rules_verified`) means a person checked them against the state
election office. Short of that, the `check` stage compares each race's rules
with two things already loaded and records the answer on the race:

- `race.rules_check`: `agrees`, `differs`, or empty when there was nothing to
  compare;
- `race.rules_check_basis`: `calendar`, `count` or `calendar and count`;
- `race.rules_check_note`: what was compared and what differs.

The calendar says whether the state schedules a primary runoff or a general
runoff. The count says whether a runoff was held, whether a contest was won
with under half the votes and no runoff after it, and how many candidates
went on from a primary. Ranked-choice counting is tested by neither. This
check never sets `rules_verified`. A race that differs is listed as a warning
by `python -m pipeline check --election ...`; fix the election file, run the
`roster` stage, and check again.
