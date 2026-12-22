"""Builds the map and place files the site's House pages and search read.

    python tools/build_maps.py [--refresh] [--only house|legislatures]

Everything comes from the Census Bureau: the districts of the 120th Congress
(the ones elected in 2026), state legislative districts, state outlines cut at
the shoreline, and its lists of cities and ZIP code areas. Downloads are kept in .cache/census. Needs
mapshaper (`npm install` in web/) and shapely (`pip install shapely`).

Writes, under web/public/maps/:
  states.json          every state's outline, for the national map
  cd/<st>.json         a state's districts, simplified for drawing
  lookup/<st>.json     the same districts in finer detail, for placing an address
  sld/<st>-upper.json  a state senate's districts, simplified for drawing
  sld/<st>-lower.json  the same for the state house
  places.json          each ZIP code area and city -> the district its center is in
"""
import csv
import io
import json
import re
import subprocess
import sys
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests
from shapely.geometry import Point, shape
from shapely.strtree import STRtree

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / ".cache" / "census"
OUT = ROOT / "web" / "public" / "maps"
CENSUS = "https://www2.census.gov/geo"
FIPS = {"01": "AL", "02": "AK", "04": "AZ", "05": "AR", "06": "CA", "08": "CO", "09": "CT", "10": "DE", "12": "FL",
        "13": "GA", "15": "HI", "16": "ID", "17": "IL", "18": "IN", "19": "IA", "20": "KS", "21": "KY", "22": "LA",
        "23": "ME", "24": "MD", "25": "MA", "26": "MI", "27": "MN", "28": "MS", "29": "MO", "30": "MT", "31": "NE",
        "32": "NV", "33": "NH", "34": "NJ", "35": "NM", "36": "NY", "37": "NC", "38": "ND", "39": "OH", "40": "OK",
        "41": "OR", "42": "PA", "44": "RI", "45": "SC", "46": "SD", "47": "TN", "48": "TX", "49": "UT", "50": "VT",
        "51": "VA", "53": "WA", "54": "WV", "55": "WI", "56": "WY"}
LINES = "TIGER2026/CD/tl_2026_{fips}_cd120.zip"          # change these two for another Congress
DISTRICT_FIELD = "CD120FP"
STATES = "tiger/GENZ2025/shp/cb_2025_us_state_500k.zip"
SEATS = {"upper": ("SLDU", "tiger/TIGER2026/SLDU/tl_2026_{fips}_sldu.zip"),
         "lower": ("SLDL", "tiger/TIGER2026/SLDL/tl_2026_{fips}_sldl.zip")}      # change the year for newer lines
# Words the Census puts after a place's name ("Lansing city", "Okemos CDP").
KINDS = (" city and borough", " municipality", " city", " town", " village", " borough", " CDP", " township",
         " (balance)", " consolidated government", " metropolitan government", " unified government", " urban county")


def fetch(path: str, refresh: bool) -> Path:
    target = CACHE / path.rsplit("/", 1)[-1]
    if refresh or not target.exists():
        CACHE.mkdir(parents=True, exist_ok=True)
        response = requests.get(f"{CENSUS}/{path}", timeout=300)
        response.raise_for_status()
        target.write_bytes(response.content)
    return target


def unpack(archive: Path, folder: str) -> Path:
    where = CACHE / folder
    with zipfile.ZipFile(archive) as z:
        z.extractall(where)
    return where


def mapshaper(*args: str) -> None:
    subprocess.run(["npx", "--prefix", str(ROOT / "web"), "mapshaper", *args], check=True, capture_output=True)


def race_id(state: str, district: str) -> str:
    """The same address the pipeline gives the race: 'mi-07', 'wy-al'."""
    return f"{state.lower()}-{'al' if district == '00' else district}"


def table(archive: Path) -> list[dict]:
    with zipfile.ZipFile(archive) as z:
        text = z.read(z.namelist()[0]).decode("utf-8-sig")
    return [{key.strip(): value.strip() for key, value in row.items()}
            for row in csv.DictReader(io.StringIO(text), delimiter="|")]


def write(path: Path, features: list) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"type": "FeatureCollection", "features": features}, separators=(",", ":")))


def state_outlines(refresh: bool) -> Path:
    return unpack(fetch(STATES, refresh), "states") / "cb_2025_us_state_500k.shp"


def seat_name(code: str, name: str) -> str:
    """The district as Open States names it: '7', '10A', 'Third Middlesex', 'Addison-1', 'Belknap 1'."""
    if re.fullmatch(r"0*\d+[A-Z]?", code) and re.search(r"(D|Subd)istrict \d+[A-Z]?$", name):
        return code.lstrip("0")
    name = re.sub(r"^State (Senate|House) District ", "", name)
    name = re.sub(r"( State House| Senatorial)? District$", "", name)
    return re.sub(r" 0+(\d)", r" \1", name)


def legislatures(refresh: bool = False) -> dict:
    states_shp = state_outlines(refresh)
    work = CACHE / "work"
    work.mkdir(exist_ok=True)

    def build(job: tuple[str, str]) -> int:
        chamber, fips = job
        field, address = SEATS[chamber]
        state = FIPS[fips].lower()
        shp = unpack(fetch(address.format(fips=fips), refresh), "sld") / f"tl_2026_{fips}_{field.lower()}.shp"
        outline, drawn = work / f"{state}-{chamber}-outline.json", work / f"{state}-{chamber}.json"
        mapshaper(str(states_shp), "-filter", f"STATEFP == '{fips}'", "-o", "gj2008", str(outline))
        mapshaper(str(shp), "-filter", f"!{field}ST.startsWith('ZZ')", "-clip", str(outline), "-simplify", "4%", "keep-shapes",
                  "-filter-fields", f"{field}ST,NAMELSAD", "-o", "gj2008", "precision=0.0005", str(drawn))
        features = json.loads(drawn.read_text())["features"]
        for feature in features:
            census = feature["properties"]
            feature["properties"] = {"district": seat_name(census[f"{field}ST"], census["NAMELSAD"])}
        write(OUT / "sld" / f"{state}-{chamber}.json", features)
        return len(features)

    jobs = [(chamber, fips) for chamber in SEATS for fips in FIPS if (chamber, FIPS[fips]) != ("lower", "NE")]   # Nebraska has one chamber
    with ThreadPoolExecutor(3) as pool:
        return {"state_districts": sum(pool.map(build, jobs))}


def main(refresh: bool = False) -> dict:
    for fips in FIPS:
        unpack(fetch("tiger/" + LINES.format(fips=fips), refresh), "shp")
    states_shp = state_outlines(refresh)
    work = CACHE / "work"
    work.mkdir(exist_ok=True)
    shapes = [str(path) for path in sorted((CACHE / "shp").glob("tl_*_cd120.shp"))]
    common = ["-i", *shapes, "combine-files", "-merge-layers", "name=cd", "-filter", f"{DISTRICT_FIELD} != 'ZZ'",
              "-clip", str(states_shp)]            # the Census lines run out into the water; cut them at the shore
    keep = ["-filter-fields", f"STATEFP,{DISTRICT_FIELD}"]
    mapshaper(*common, "-simplify", "4%", "keep-shapes", *keep, "-o", "gj2008", "precision=0.001", str(work / "draw.json"))
    mapshaper(*common, "-simplify", "12%", "keep-shapes", *keep, "-o", "gj2008", "precision=0.0001", str(work / "fine.json"))
    mapshaper(str(work / "draw.json"), "-dissolve", "STATEFP", "-simplify", "25%", "keep-shapes",
              "-o", "gj2008", "precision=0.01", str(work / "states.json"))

    def by_state(path: Path) -> dict[str, list]:
        found: dict[str, list] = {}
        for feature in json.loads(path.read_text())["features"]:
            state = FIPS[feature["properties"]["STATEFP"]]
            district = feature["properties"].get(DISTRICT_FIELD)
            feature["properties"] = {"state": state} | ({"district": district, "race": race_id(state, district)} if district else {})
            found.setdefault(state, []).append(feature)
        return found

    draw, fine = by_state(work / "draw.json"), by_state(work / "fine.json")
    for state in draw:
        order = lambda feature: feature["properties"]["district"]
        write(OUT / "cd" / f"{state.lower()}.json", sorted(draw[state], key=order))
        if len(fine[state]) > 1:          # a state that is one district needs no looking up
            write(OUT / "lookup" / f"{state.lower()}.json", sorted(fine[state], key=order))
    write(OUT / "states.json", [f for features in sorted(by_state(work / "states.json").items()) for f in features[1]])

    # Which district the centre of each ZIP code area and city falls in.
    districts = [(shape(f["geometry"]), f["properties"]["race"]) for features in fine.values() for f in features]
    tree = STRtree([geometry for geometry, _ in districts])

    def district_at(lat: str, lon: str) -> str | None:
        point = Point(float(lon), float(lat))
        for index in tree.query(point):
            if districts[index][0].contains(point):
                return districts[index][1]
        return None

    zips = {}
    for row in table(fetch("docs/maps-data/data/gazetteer/2025_Gazetteer/2025_Gaz_zcta_national.zip", refresh)):
        race = district_at(row["INTPTLAT"], row["INTPTLONG"])
        if race:
            zips[row["GEOID"]] = race
    cities = []
    for row in table(fetch("docs/maps-data/data/gazetteer/2025_Gazetteer/2025_Gaz_place_national.zip", refresh)):
        if row["USPS"] not in FIPS.values():
            continue
        race = district_at(row["INTPTLAT"], row["INTPTLONG"])
        name = row["NAME"]
        for kind in KINDS:
            if name.endswith(kind):
                name = name[: -len(kind)]
                break
        if race:
            cities.append([name, row["USPS"], race, int(row["ALAND"]) // 1_000_000])
    cities.sort(key=lambda city: (city[0], city[1]))
    (OUT / "places.json").write_text(json.dumps(
        {"source": "U.S. Census Bureau: districts of the 120th Congress, 2025 gazetteer", "zips": zips, "cities": cities},
        separators=(",", ":")))
    return {"states": len(draw), "districts": sum(len(v) for v in draw.values()), "zips": len(zips), "cities": len(cities)}


if __name__ == "__main__":
    only = sys.argv[sys.argv.index("--only") + 1] if "--only" in sys.argv else None
    done = {}
    if only != "legislatures":
        done |= main("--refresh" in sys.argv)
    if only != "house":
        done |= legislatures("--refresh" in sys.argv)
    print(json.dumps(done, indent=2))
