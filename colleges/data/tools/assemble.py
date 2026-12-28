"""Write the five loader CSVs from the fetched work CSVs plus the manual files.

Usage (backend venv, because the column lists come from colleges.loader):
    python -I colleges/data/tools/assemble.py --work DIR

Inputs: josaa_orcr.csv, josaa_seats.csv, ugc_universities.csv, bihar_engineering.csv
and nmc_medical.csv (every state's government medical colleges, Bihar's included) in DIR; matches.csv (source, source_name, slug), base_facts.csv
(slug, field, value, source_url, source_title, checked) and josaa_unmatched_review.csv
beside this script. Every written value comes from one of these files.

A college lacking a required field (name, city, state, ownership_type) is listed in
DIR/needs_research.csv and held back together with its courses and cutoffs.
"""
import argparse
import csv
import gzip
import json
import os
import re
import sys
from datetime import date
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent
DATA_DIR = TOOLS_DIR.parent
# -I leaves both the script directory and the project root off sys.path.
sys.path.insert(0, str(TOOLS_DIR))
sys.path.insert(0, str(DATA_DIR.parent.parent))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "core.settings")
os.environ.setdefault("DEBUG", "True")

import django  # noqa: E402

django.setup()

from django.utils.text import slugify  # noqa: E402

from colleges.loader import BANNED_WORD_RE, COLUMNS, COVERABLE_FIELDS  # noqa: E402
from describe import describe  # noqa: E402
from parsing import match_key, normalize_name, parse_duration_years  # noqa: E402
from nirf import loose_key, read_all as read_nirf, tidy_city, tidy_name  # noqa: E402
from moe_parse import parse_record  # noqa: E402
from places import canonical_state, city_from_address, confirmed_city, district_from_address, find_pin, pin_district, streams_from_name  # noqa: E402

JOSAA_BASE = "https://josaa.admissions.nic.in/applicant/seatmatrix/"
ORCR_URL = JOSAA_BASE + "openingclosingrankarchieve.aspx"
SEATS_URL = JOSAA_BASE + "seatmatrixinfo.aspx"
UGC_URL = "https://www.ugc.gov.in/universitydetails/university"
NIRF_DIR = DATA_DIR / "raw" / "nirf"
POSTAL_URL = "https://api.postalpincode.in/pincode/"
MOE_URL = "https://data.gov.in/resource/list-all-colleges-2012-2013"

TITLES = {
    ORCR_URL: "JoSAA opening and closing ranks archive",
    SEATS_URL: "JoSAA seat matrix, academic year 2026-27",
    UGC_URL: "UGC list of universities",
    POSTAL_URL: "India Post pin-code directory (api.postalpincode.in)",
    MOE_URL: "Ministry of Education: list of all colleges, 2012-13 (data.gov.in)",
}

# The seat matrix is the 2026-27 page; the newest rank archive is 2025.
SEATS_ACADEMIC_YEAR = "2026-27"
CUTOFF_YEAR = 2025

REQUIRED_FIELDS = ("name", "city", "state")  # unless the college has a district; an owner only where a source states it

# NMC management type -> ownership_type
NMC_OWNERSHIP = {"Government": "Government", "Private": "Private", "Trust": "Private"}

# UGC category -> (institution_type, ownership_type; "" where the list is silent)
UGC_CATEGORIES = {
    "Central": ("Central university", "Government"),
    "State": ("State university", "Government"),
    "State Private": ("Private university", "Private"),
    "Deemed": ("Deemed university", ""),
}

SLUG_ABBREVIATIONS = (
    ("indian institute of engineering science and technology", "iiest"),
    ("international institute of information technology", None),
    ("indian institute of information technology", "iiit"),
    ("indian institute of technology", "iit"),
    ("national institute of technology", "nit"),
)
MAX_SLUG = 120


def load_postal():
    """India Post pin-code records saved by postal.py (confirm a town named in an address)."""
    paths = sorted((DATA_DIR / "raw" / "postal").glob("*pincodes*.json.gz"))
    return json.loads(gzip.decompress(paths[-1].read_bytes())) if paths else {}


POSTAL = load_postal()


def clean(text):
    return re.sub(r"\s+", " ", text or "").strip()


def read_csv(path):
    with open(path, encoding="utf-8-sig", newline="") as handle:
        return [{key: (value or "").strip() for key, value in row.items()} for row in csv.DictReader(handle)]


def write_csv(path, columns, rows):
    with open(path, "w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, columns, lineterminator="\n", restval="")
        writer.writeheader()
        writer.writerows(rows)


def retrieved(source, pattern):
    """Retrieval date of the newest raw snapshot, taken from its file name."""
    names = sorted(path.name for path in (DATA_DIR / "raw" / source).glob(f"*{pattern}*"))
    if not names:
        raise SystemExit(f"no raw snapshot matching {pattern!r} in raw/{source}")
    return names[-1][:10]


def cut_slug(slug):
    slug = re.sub(r"-+", "-", slug.replace("_", "-")).strip("-")
    if len(slug) <= MAX_SLUG:
        return slug
    return slug[:MAX_SLUG + 1].rsplit("-", 1)[0]


def base_slug(name, institute_type=""):
    """<abbr>-<place> for IITs, NITs, IIITs and IIEST; the slugified name otherwise."""
    if institute_type in ("IIT", "NIT", "IIIT"):
        lowered = name.lower()
        for phrase, abbreviation in SLUG_ABBREVIATIONS:
            position = lowered.find(phrase)
            if position < 0:
                continue
            if abbreviation is None:
                break
            place = name[position + len(phrase):]
            place = re.sub(r"\(\s*IIIT\w*\s*\)", " ", place)
            # "Design & Manufacturing" and "& Management" belong to the name, not the place.
            place = re.sub(r"^[\s,]*(design\s*(&|and)\s*manufactur\w*|(&|and)\s*management)", " ",
                           place, flags=re.I)
            return cut_slug(slugify(f"{abbreviation} {place}"))
    return cut_slug(slugify(name))


class Candidate:
    def __init__(self, slug, name):
        self.slug = slug
        self.values = {}  # field -> (value, source url); the first source wins
        self.streams = []
        self.streams_url = ""
        self.list_url = ""
        self.university = ""
        self.set("name", name, "")

    def set(self, field, value, url, *, override=False):
        if value and (override or field not in self.values or not self.values[field][1]):
            self.values[field] = (value, url)

    def get(self, field):
        return self.values.get(field, ("", ""))[0]


class Colleges:
    def __init__(self, matches):
        self.matches = matches  # (source, source_name) -> slug
        self.by_slug = {}
        self.by_name = {}  # normalized name -> slug

    def add(self, source, name, url, *, institute_type="", city=""):
        name = clean(name)
        key = normalize_name(name)
        slug = self.matches.get((source, name)) or self.by_name.get(key)
        if slug is None:
            slug = base_slug(name, institute_type)
            if slug in self.by_slug:
                if not city:
                    raise SystemExit(f"slug collision on {slug!r} for {name!r}: settle it in matches.csv")
                slug = cut_slug(slugify(f"{slug} {city}"))
                if slug in self.by_slug:
                    raise SystemExit(f"slug collision on {slug!r} for {name!r}: settle it in matches.csv")
        candidate = self.by_slug.get(slug)
        if candidate is None:
            candidate = self.by_slug[slug] = Candidate(slug, name)
            candidate.list_url = url
        candidate.set("name", name, url)
        self.by_name.setdefault(key, slug)
        return candidate


def add_josaa(colleges, orcr, seats):
    """Returns {normalized institute name: candidate}."""
    found = {}
    types = {row["institute"]: row["institute_type"] for row in orcr}
    institutes = [(name, types[name], ORCR_URL) for name in sorted(types)]
    known = {normalize_name(name) for name in types}
    institutes += [(name, "", SEATS_URL) for name in sorted({row["institute"] for row in seats})
                   if normalize_name(name) not in known]
    for name, institute_type, url in institutes:
        college = colleges.add("josaa", name, url, institute_type=institute_type)
        if institute_type in ("IIT", "NIT"):  # IIEST is listed by JoSAA under NIT
            college.set("institution_type", institute_type, url)
            college.set("ownership_type", "Government", url)
        elif institute_type == "IIIT":  # MoE or PPP is not stated by JoSAA
            college.set("institution_type", "IIIT", url)
        college.streams, college.streams_url = ["Engineering"], url
        found[normalize_name(name)] = college
    return found


def add_bihar(colleges, engineering):
    for row in engineering:
        url = row["source_url"]
        if not row["ownership_as_listed"].lower().startswith("gov"):
            raise SystemExit(f"unexpected ownership {row['ownership_as_listed']!r} for {row['name']!r}")
        college = colleges.add("bihar", row["name"], url, city=row["city"])
        city = row["city"] or confirmed_city(row["address_as_listed"], find_pin(row["address_as_listed"]), POSTAL)
        college.set("city", city, url)
        if not city:  # no town the pin confirms: the pin's district, from India Post, stands in
            college.set("district", pin_district(find_pin(row["address_as_listed"]), POSTAL), POSTAL_URL)
        college.set("state", "Bihar", url)
        college.set("ownership_type", "Government", url)
        college.set("institution_type", "Affiliated college", url)
        college.streams, college.streams_url = ["Engineering"], url


def add_nmc(colleges, rows):
    """Medical colleges of every management type. Returns (candidate, row) pairs and the number already listed.

    A college is the same as one already present only if both the normalized name and the
    state agree (or matches.csv says so); many states have a "Government Medical College".
    """
    present = {(normalize_name(c.get("name")), c.get("state")): slug for slug, c in colleges.by_slug.items()}
    added, matched = [], 0
    for row in rows:
        name, state, url = clean(row["college_name"]), row["state"], row["source_url"]
        ownership = NMC_OWNERSHIP.get(row["management_type"])
        if ownership is None:
            raise SystemExit(f"unexpected management type {row['management_type']!r} for {name!r}")
        key = (normalize_name(name), state)
        slug = colleges.matches.get(("nmc", name)) or present.get(key)
        if slug in colleges.by_slug:
            matched += 1
        elif slug is None:
            slug = base_slug(name)
            for suffix in (row["city"], state):
                if slug in colleges.by_slug and suffix:
                    slug = cut_slug(slugify(f"{base_slug(name)} {suffix}"))
            if slug in colleges.by_slug:
                raise SystemExit(f"slug collision on {slug!r} for {name!r}: settle it in matches.csv")
        college = colleges.by_slug.get(slug)
        if college is None:
            college = colleges.by_slug[slug] = Candidate(slug, name)
            college.list_url = url
        present.setdefault(key, slug)
        college.set("name", name, url)
        city = row["city"] or confirmed_city(row["address_as_listed"], find_pin(row["address_as_listed"]), POSTAL)
        college.set("city", city, url)
        if not city:  # no town the pin confirms: the pin's district, from India Post, stands in
            college.set("district", pin_district(find_pin(row["address_as_listed"]), POSTAL), POSTAL_URL)
        college.set("state", state, url)
        college.set("ownership_type", ownership, url)
        college.set("institution_type", "Medical college", url)
        year = row["inception_year"]
        if year.isdigit() and 1800 <= int(year) <= date.today().year:
            college.set("estd_year", year, url)
        college.streams, college.streams_url = ["Medical"], url
        added.append((college, row))
    return added, matched


def mbbs_courses(added):
    courses = {}
    for college, row in added:
        seats = row["approved_seat"]
        if college.slug in courses:  # NMC lists the college twice: the seat figure would be a guess
            if courses[college.slug]["seats"] != seats:
                raise SystemExit(f"two seat figures for {college.slug!r}: settle it in matches.csv")
        courses[college.slug] = {
            "slug": college.slug, "course_name": "MBBS", "seats": seats if seats.isdigit() and int(seats) else "",
            "exams": "NEET-UG", "source_url": row["source_url"],
        }
    return list(courses.values())


def apply_ugc(colleges, ugc):
    """Fill type, ownership and state of list colleges that UGC lists as universities."""
    for row in ugc:
        name = clean(row["name"])
        slug = colleges.matches.get(("ugc", name)) or colleges.by_name.get(normalize_name(name))
        if slug is None:
            continue
        college = colleges.by_slug[slug]
        if college.get("institution_type") in ("IIT", "NIT", "IIIT", "Affiliated college", "Medical college"):
            continue
        institution_type, ownership = UGC_CATEGORIES[row["category"]]
        college.set("institution_type", institution_type, UGC_URL)
        college.set("ownership_type", ownership, UGC_URL)
        college.set("state", row["state"], UGC_URL)


UGC_FILES = (
    ("central", "Central university", "Government"),
    ("state", "State university", "Government"),
    ("state-private", "Private university", "Private"),
    ("deemed", "Deemed university", ""),  # the list does not say who runs a deemed university
)


def ugc_records():
    for kind, institution_type, ownership in UGC_FILES:
        path = sorted((DATA_DIR / "raw" / "ugc").glob(f"*universities-{kind}.json.gz"))[-1]
        for record in json.loads(gzip.decompress(path.read_bytes()))["List"]:
            yield institution_type, ownership, record


def web_address(text):
    text = clean(text)
    if not text or " " in text:
        return ""
    if not re.match(r"https?://", text, re.I):
        text = "https://" + text
    return text if re.match(r"https?://[\w.-]+\.[a-z]{2,}(/\S*)?$", text, re.I) and len(text) <= 300 else ""


def add_ugc_universities(colleges):
    """Every university on UGC's list. A university already listed (same normalized name) only gains
    its website; a new one takes state, ownership, type and website from the list and its town from
    the end of the UGC address. Returns (new, already listed, deemed with no ownership stated)."""
    known = {normalize_name(c.get("name")): slug for slug, c in colleges.by_slug.items()}
    new = listed = 0
    for institution_type, ownership, record in ugc_records():
        name, state = clean(record["uni_name"]), canonical_state(clean(record["state"]))
        if not name or not state:
            continue
        website = web_address(record.get("url"))
        slug = colleges.matches.get(("ugc", name)) or known.get(normalize_name(name))
        if slug is not None:
            listed += 1
            if website:
                colleges.by_slug[slug].set("website", website, UGC_URL)
            continue
        address = ", ".join(clean(record.get(key)) for key in ("address", "address1", "address2") if record.get(key))
        city = city_from_address(address, state)
        named_district = "" if city else district_from_address(address, state)
        if not city and not named_district:
            city = confirmed_city(address, find_pin(str(record.get("Zip") or "")) or find_pin(address), POSTAL)
        slug = base_slug(name)
        for suffix in (city, state):
            if slug in colleges.by_slug and suffix:
                slug = cut_slug(slugify(f"{base_slug(name)} {suffix}"))
        counter = 2
        while slug in colleges.by_slug:
            slug = cut_slug(f"{slugify(name)}-{counter}")
            counter += 1
        college = colleges.by_slug[slug] = Candidate(slug, name)
        college.list_url = UGC_URL
        known[normalize_name(name)] = slug
        if named_district:
            college.set("district", named_district, UGC_URL)
        elif not city:
            college.set("district", pin_district(find_pin(str(record.get("Zip") or "")) or find_pin(address), POSTAL), POSTAL_URL)
        for field, value in (("name", name), ("state", state), ("city", city), ("ownership_type", ownership),
                             ("institution_type", institution_type), ("website", website)):
            college.set(field, value, UGC_URL)
        college.streams, college.streams_url = streams_from_name(name), UGC_URL
        new += 1
    return new, listed


def moe_records():
    paths = sorted((DATA_DIR / "raw" / "moe").glob("*all-colleges-2012-13.json.gz"))
    return json.loads(gzip.decompress(paths[-1].read_bytes())) if paths else []


def add_moe_colleges(colleges):
    """Colleges from the Ministry of Education list that are not already present (same normalized
    name and state). They carry a district, no city and no owner. Returns (new, already listed)."""
    present = {(normalize_name(c.get("name")), c.get("state")) for c in colleges.by_slug.values()}
    parsed = [row for row in map(parse_record, moe_records()) if row]
    parsed.sort(key=lambda row: (row["college_id"], row["name"]))  # stable slugs from run to run
    new = listed = 0
    for row in parsed:
        key = (normalize_name(row["name"]), row["state"])
        if key in present:
            listed += 1
            continue
        if len(row["name"]) > 200:  # does not fit the name column; left for a person to shorten
            continue
        slug = base_slug(row["name"])
        for suffix in (row["district"], f"c{row['college_id']}"):
            if slug in colleges.by_slug:
                slug = cut_slug(f"{base_slug(row['name'])[:100]}-{slugify(suffix)}")
        if slug in colleges.by_slug:
            raise SystemExit(f"slug collision on {slug!r} for {row['name']!r}")
        college = colleges.by_slug[slug] = Candidate(slug, row["name"])
        college.list_url = MOE_URL
        college.university = row["university"]
        college.set("name", row["name"], MOE_URL)
        for field in ("district", "state", "institution_type"):
            college.set(field, row[field], MOE_URL)
        present.add(key)
        new += 1
    return new, listed


def flat(text):
    return " ".join(re.findall(r"[a-z0-9]+", str(text or "").lower().replace("&", " and ")))


PLACE_ALIASES = (("bengaluru", "bangalore"), ("gurugram", "gurgaon"), ("prayagraj", "allahabad"),
                 ("kolkata", "calcutta"), ("kochi", "cochin"), ("mangaluru", "mangalore"),
                 ("mysuru", "mysore"), ("thiruvananthapuram", "trivandrum"), ("vadodara", "baroda"),
                 ("ahmedabad", "ahmadabad"), ("kanyakumari", "kanniyakumari"), ("puducherry", "pondicherry"))


def with_aliases(places):
    places = {place for place in places if place}
    for a, b in PLACE_ALIASES:
        if a in places or b in places:
            places |= {a, b}
    return places


def same_place(college, nirf_city):
    """False only when the college's own city or district is known and differs from NIRF's city
    (which its name may still contain, as in 'Manipal Institute of Technology, Manipal')."""
    places = with_aliases({flat(college.get("city")), flat(college.get("district"))})
    cities = with_aliases({flat(nirf_city)})
    return (not places or not cities or bool(places & cities)
            or any(f" {city} " in f" {flat(college.get('name'))} " for city in cities))


def find_college(colleges, by_state, name, state, city):
    """The one college a NIRF row names: the same normalized name in the state, or the same name once
    spelling and a trailing place are ignored (and the city fits); None if none or several fit."""
    exact = normalize_name(name)
    same_name = [slug for slug in by_state.get(state, ()) if normalize_name(colleges.by_slug[slug].get("name")) == exact]
    if len(same_name) == 1:
        return same_name[0]
    if same_name:
        same_name = [slug for slug in same_name if same_place(colleges.by_slug[slug], city)]
        return same_name[0] if len(same_name) == 1 else None
    row_places = with_aliases({flat(state), flat(city)})
    key = loose_key(name, row_places)
    found = []
    for slug in by_state.get(state, ()):
        c = colleges.by_slug[slug]
        places = with_aliases({flat(c.get("state")), flat(c.get("city")), flat(c.get("district")), flat(city)})
        if loose_key(c.get("name"), places) == key and same_place(c, city):
            found.append(slug)
    return found[0] if len(found) == 1 else None


def add_nirf(colleges, rows):
    """NIRF ranked rows -> rankings. A row joins the college it names (matches.csv first, then
    find_college); any other row becomes a new college with the city and state NIRF gives, and its
    owner stays blank. Returns (ranking rows, new, matched)."""
    by_state = {}
    for slug, c in colleges.by_slug.items():
        by_state.setdefault(c.get("state"), []).append(slug)
    rankings, new, matched, ranked = [], 0, 0, set()
    for row in sorted(rows, key=lambda r: (r["list"], r["rank"], r["id"])):
        name, state = tidy_name(row["name"]), canonical_state(row["state"])
        url = row["source_url"]
        slug = colleges.matches.get(("nirf", name)) or find_college(colleges, by_state, name, state, row["city"])
        if slug is not None and (slug, row["list"], row["year"]) in ranked:
            slug = None  # two colleges with one name in the same list: the second is a different college
        if slug is not None:
            matched += 1
            if not colleges.by_slug[slug].get("city") and not colleges.by_slug[slug].get("district"):
                colleges.by_slug[slug].set("city", row["city"], url)  # NIRF names the city
        else:
            slug = base_slug(name)
            for suffix in (row["city"], state):
                if slug in colleges.by_slug and suffix:
                    slug = cut_slug(slugify(f"{base_slug(name)} {suffix}"))
            if slug in colleges.by_slug:
                raise SystemExit(f"slug collision on {slug!r} for {name!r}: settle it in matches.csv")
            college = colleges.by_slug[slug] = Candidate(slug, name)
            college.list_url = url
            for field, value in (("name", name), ("city", row["city"]), ("state", state)):
                college.set(field, value, url)
            by_state.setdefault(state, []).append(slug)
            new += 1
        ranked.add((slug, row["list"], row["year"]))
        rankings.append({"slug": slug, "framework": "NIRF", "list": row["list"], "year": row["year"],
                         "rank": row["rank"], "source_url": url})
    return rankings, new, matched


def apply_base_facts(colleges, facts):
    """Researched facts override list values and carry their own source."""
    titles, checked, seen = {}, {}, set()
    for fact in facts:
        slug, field = fact["slug"], fact["field"]
        if slug not in colleges.by_slug:
            raise SystemExit(f"base_facts.csv: unknown slug {slug!r}")
        if field not in COVERABLE_FIELDS:
            raise SystemExit(f"base_facts.csv: unknown field {field!r} for {slug!r}")
        if (slug, field) in seen:
            raise SystemExit(f"base_facts.csv: {field!r} is given twice for {slug!r}")
        if not (fact["value"] and fact["source_url"] and fact["checked"]):
            raise SystemExit(f"base_facts.csv: {slug!r} {field!r} needs value, source_url and checked")
        seen.add((slug, field))
        college, url = colleges.by_slug[slug], fact["source_url"]
        if field == "streams":
            college.streams = [item.strip() for item in fact["value"].split("|") if item.strip()]
            college.streams_url = url
        else:
            college.set(field, fact["value"], url, override=True)
        titles[url] = fact["source_title"]
        checked[(slug, url)] = max(fact["checked"], checked.get((slug, url), ""))
    return titles, checked


def josaa_courses(orcr, seats, review, institutes):
    """Courses keyed by (slug, course name), and the cutoff rows that point at them."""
    seat_rows = {row["match_key"]: row for row in seats}
    renames = {}
    for row in review:
        if row["classification"] == "rename_candidate":
            target = match_key(row["institute"], row["seat_program"])
            if target not in seat_rows:
                raise SystemExit(f"review file: no seat row for {row['institute']!r} / {row['seat_program']!r}")
            renames[match_key(row["institute"], row["orcr_program"])] = target
    unused = set(renames) - {row["match_key"] for row in orcr}
    if unused:
        raise SystemExit(f"review file: rename keys not in josaa_orcr.csv: {sorted(unused)}")

    courses = {}

    def course(institute, program, seat_count, url):
        college = institutes[normalize_name(institute)]
        key = (college.slug, program)
        if key not in courses:
            courses[key] = {
                "slug": college.slug, "course_name": program,
                "duration_years": str(parse_duration_years(program) or ""),
                "seats": seat_count, "seats_academic_year": SEATS_ACADEMIC_YEAR if seat_count else "",
                "exams": "JEE Advanced" if college.get("institution_type") == "IIT" else "JEE Main",
                "source_url": url,
            }
        return courses[key]

    by_key = {key: course(row["institute"], row["program"], row["seats"], SEATS_URL)
              for key, row in seat_rows.items()}
    cutoffs, unreviewed = [], set()
    reviewed = {match_key(row["institute"], row["orcr_program"]) for row in review}
    for row in orcr:
        key = renames.get(row["match_key"], row["match_key"])
        target = by_key.get(key)
        if target is None:  # not on the seat matrix: the rank archive is its source
            if key not in reviewed:
                unreviewed.add(key)
            target = course(row["institute"], row["program"], "", ORCR_URL)
        cutoffs.append({
            "slug": target["slug"], "course_name": target["course_name"], "counselling": "JoSAA",
            "exam": target["exams"], "year": CUTOFF_YEAR, "round": row["round"], "quota": row["quota"],
            "seat_type": row["seat_type"], "gender_pool": row["gender_pool"],
            "opening_rank": row["opening_rank"], "closing_rank": row["closing_rank"],
            "preparatory": "Y" if row["preparatory"] == "true" else "N", "source_url": ORCR_URL,
        })
    for key in sorted(unreviewed):
        print(f"warning: ORCR programme without seat row is not in the review file: {key}")
    return list(courses.values()), cutoffs


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--work", required=True, type=Path)
    parser.add_argument("--out", type=Path, default=DATA_DIR)
    parser.add_argument("--matches", type=Path, default=TOOLS_DIR / "matches.csv")
    parser.add_argument("--base-facts", type=Path, default=TOOLS_DIR / "base_facts.csv")
    args = parser.parse_args()

    orcr = read_csv(args.work / "josaa_orcr.csv")
    seats = read_csv(args.work / "josaa_seats.csv")
    colleges = Colleges({(row["source"], clean(row["source_name"])): row["slug"]
                         for row in read_csv(args.matches)})
    institutes = add_josaa(colleges, orcr, seats)
    add_bihar(colleges, read_csv(args.work / "bihar_engineering.csv"))
    medical, medical_matched = add_nmc(colleges, read_csv(args.work / "nmc_medical.csv"))
    apply_ugc(colleges, read_csv(args.work / "ugc_universities.csv"))
    universities_new, universities_listed = add_ugc_universities(colleges)
    moe_new, moe_listed = add_moe_colleges(colleges)
    fact_titles, fact_checked = apply_base_facts(colleges, read_csv(args.base_facts))
    nirf_rows = [{**row, "city": tidy_city(row["city"])} for row in read_nirf(NIRF_DIR)]
    rankings, nirf_new, nirf_matched = add_nirf(colleges, nirf_rows)

    ugc_date = retrieved("ugc", "universities")
    list_dates = {
        ORCR_URL: retrieved("josaa", "orcr-"),
        SEATS_URL: retrieved("josaa", "seatmatrix"),
        UGC_URL: ugc_date,
        MOE_URL: retrieved("moe", "all-colleges-2012-13"),
        POSTAL_URL: retrieved("postal", "pincodes"),
    }
    titles = dict(TITLES)
    nirf_checked = (NIRF_DIR / "RETRIEVED.txt").read_text().strip() if (NIRF_DIR / "RETRIEVED.txt").exists() else ""
    for row in nirf_rows:
        list_dates[row["source_url"]] = nirf_checked
        titles[row["source_url"]] = f"NIRF {row['year']} {row['list']} ranking"
    for marker, source, pattern, title in (
        ("UGEAC", "bihar", "UGEAC", "BCECEB UGEAC 2026 seat matrix"),
        ("nmc.org.in", "nmc", "nmc-mbbs", "NMC list of colleges teaching MBBS"),
    ):
        for college in colleges.by_slug.values():
            if marker in college.list_url:
                list_dates[college.list_url] = retrieved(source, pattern)
                titles[college.list_url] = title

    for college in colleges.by_slug.values():  # one spelling per state across every source
        if college.get("state"):
            college.values["state"] = (canonical_state(college.get("state")), college.values["state"][1])

    written, held, college_rows, source_rows = set(), [], [], []
    for slug, college in sorted(colleges.by_slug.items()):
        required = ("name", "state") if college.get("district") else REQUIRED_FIELDS
        missing = [field for field in required if not college.get(field)]
        if missing:
            held.append({"slug": slug, "name": college.get("name"), "missing_fields": "|".join(missing),
                         "candidate_source_url": college.list_url})
            continue
        written.add(slug)
        estd = college.get("estd_year")
        row = {field: college.get(field) for field in COVERABLE_FIELDS if field != "streams"}
        row.update(slug=slug, streams="|".join(college.streams),
                   description=describe(row["name"], row["institution_type"], row["ownership_type"],
                                        row["city"], row["state"], int(estd) if estd else None, None,
                                        district=row["district"]))
        if college.university and row["institution_type"] == "Affiliated college":
            row["description"] += f" It is listed as affiliated to {college.university}."
        if BANNED_WORD_RE.search(row["description"]):  # a college whose own name has such a word
            row["description"] = ""
        college_rows.append(row)

        covers = {}
        for field in COVERABLE_FIELDS:
            url = college.streams_url if field == "streams" else college.values.get(field, ("", ""))[1]
            if url:
                covers.setdefault(url, []).append(field)
        for url, fields in sorted(covers.items()):
            source_rows.append({
                "slug": slug, "url": url, "title": titles.get(url) or fact_titles.get(url, ""),
                "covers": "|".join(fields), "checked": fact_checked.get((slug, url)) or list_dates[url],
            })

    courses, cutoffs = josaa_courses(orcr, seats, read_csv(TOOLS_DIR / "josaa_unmatched_review.csv"), institutes)
    courses += mbbs_courses(medical)
    courses = sorted((row for row in courses if row["slug"] in written),
                     key=lambda row: (row["slug"], row["course_name"]))
    for row in courses:
        row["checked"] = list_dates[row["source_url"]]
    # The sort is stable, so rows of one course keep the order of the rank archive.
    cutoffs = sorted((row for row in cutoffs if row["slug"] in written),
                     key=lambda row: (row["slug"], row["course_name"]))

    args.out.mkdir(parents=True, exist_ok=True)
    for name, rows in (("colleges.csv", college_rows), ("sources.csv", source_rows), ("rankings.csv", rankings),
                       ("courses.csv", courses), ("cutoffs.csv", cutoffs)):
        write_csv(args.out / name, COLUMNS[name], rows)
    write_csv(args.work / "needs_research.csv", ("slug", "name", "missing_fields", "candidate_source_url"), held)

    print(f"candidate colleges: {len(colleges.by_slug)}; written: {len(college_rows)}; "
          f"held for research: {len(held)} (see {args.work / 'needs_research.csv'})")
    print(f"NIRF rows: {len(nirf_rows)}; matched to colleges: {nirf_matched}; new colleges: {nirf_new}")
    print(f"Ministry of Education colleges: {moe_new} new, {moe_listed} already listed")
    print(f"UGC universities: {universities_new} new, {universities_listed} already listed")
    print(f"NMC medical colleges: {len(medical)}; already listed elsewhere: {medical_matched}; "
          f"written: {len({c.slug for c, _ in medical} & written)}")
    print(f"sources: {len(source_rows)}; rankings: {len(rankings)}; "
          f"courses: {len(courses)}; cutoffs: {len(cutoffs)}")


if __name__ == "__main__":
    main()
