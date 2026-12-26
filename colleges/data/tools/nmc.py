"""Medical colleges of every state, from the National Medical Commission.

Usage: python -I nmc.py --out DIR [--from-raw]
Source: NMC's list of colleges teaching MBBS (nmc.org.in), every management type
(Government, Private, Trust). Writes nmc_medical.csv to DIR (college_name,
state, city, address_as_listed, management_type, inception_year, approved_seat,
source_url). Gzipped snapshots go to colleges/data/raw/nmc/ with only the college and
place fields; the per-college response also carries named officials' phone numbers and
emails, which are never kept. --from-raw rebuilds the CSV from the newest snapshots.

NMC's "city" field is free text (it holds street names, localities and sometimes
the wrong town), so a city is written only where the college name and the record's
address or city field agree on it. Otherwise it is left blank.
"""
import argparse
import csv
import gzip
import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import parsing  # noqa: E402

NMC_LIST = "https://nmc.org.in/college-courses/list"
NMC_DETAIL = "https://nmc.org.in/college-courses/detail/{}"
NMC_PAGE = "https://nmc.org.in/page/information-desk-for-students-to-study-in-india-list-of-college-teaching-mbbs"
JSON_HEADERS = {"Accept": "application/json", "X-Requested-With": "XMLHttpRequest"}
LIST_FIELDS = ("id", "college_id", "college_code", "college_name", "course_name", "state_name",
               "university_name", "management_type", "inception_year", "approved_seat", "updated_date")
DETAIL_FIELDS = ("id", "college_code", "college_name", "management_type", "state_name",
                 "address", "city", "pincode")
COLUMNS = ("college_name", "state", "city", "address_as_listed", "management_type",
           "inception_year", "approved_seat", "source_url")
# Words that mark a street or locality, not a town.
NOT_A_TOWN = {"road", "rd", "marg", "path", "rajpath", "street", "colony", "sector", "campus", "block",
              "post", "via", "near", "dist", "district", "village", "vill", "hospital", "college",
              "medical", "chowk", "bagh", "enclave", "area", "phase", "opp", "bypass", "highway"}
# Districts, regions and city neighbourhoods that records give where a town belongs.
NOT_THE_TOWN = {"kashmir", "omandurar", "andheri", "beltola", "asaripallam", "dighi dumka", "nalhar",
                "kodagu", "the nilgiris", "wayanad", "idukki", "kandhamal", "panchmahal", "sindhudurg",
                "saran", "nalanda", "nadia", "palamu", "yadadri", "jayashankar bhupalpally",
                "kumuram bheem", "bhadradri kothagudem", "ambedkarnagar", "sonebhadra", "siddharthnagar"}
STATE_AS_CITY = {"delhi", "chandigarh", "puducherry"}


def clean(text):
    return re.sub(r"\s+", " ", str(text or "")).strip(" ,")


def words(text):
    return " " + " ".join(re.findall(r"[a-z]+", str(text or "").lower())) + " "


def plausible(value, state):
    """A one- or two-word place name that is not a street, a locality or just the state."""
    if not re.fullmatch(r"[A-Za-z]{3,}(?: [A-Za-z]+)?", value):
        return False
    parts = value.lower().split()
    if value.lower() in NOT_THE_TOWN:
        return False
    if NOT_A_TOWN & set(parts) or (len(parts) > 1 and parts[-1] == "nagar" and parts[0] != "new"):
        return False
    return value.lower() != state.lower() or value.lower() in STATE_AS_CITY


def mentioned(value, text):
    """True if value is a whole-word mention in text that is not part of a road's name."""
    pattern = rf"(?<= ){re.escape(words(value).strip())}(?= )(?! (?:road|rd|marg|highway|bypass) )"
    return bool(re.search(pattern, words(text)))


def town(city, address, name, state):
    """The town, only where the record states it twice; otherwise ''.

    NMC appends the city field to the end of the address, so that copy is cut off
    before the address is read. The town is then either the last comma part of the
    college name that the address repeats, or a city field that the name repeats.
    """
    city, address, name = clean(city), clean(address), clean(name)
    body = clean(address[:-len(city)]) if city and address.lower().endswith(city.lower()) else address
    parts = name.split(",")
    value = ""
    if len(parts) > 1:
        last = re.sub(r"\s*\(.*?\)|[.\-\s\d]+$", "", clean(parts[-1])).strip()
        if plausible(last, state) and mentioned(last, body):
            value = last
    if not value:
        candidate = city.rstrip(".")
        if plausible(candidate, state) and mentioned(candidate, name):
            value = candidate
    return value.title() if value.isupper() or value.islower() else value


def fetch(session):
    listed, page, last = [], 1, 1
    while page <= last:
        j = parsing.polite_get(session, NMC_LIST, params={"page": page, "per_page": 100, "search": ""},
                               headers=JSON_HEADERS).json()
        last = j["pagination"]["last_page"]
        listed += [{k: d.get(k) for k in LIST_FIELDS} for d in j["data"]]
        page += 1
    if len(listed) != j["pagination"]["total"]:
        raise RuntimeError(f"fetched {len(listed)} records; NMC reports {j['pagination']['total']}")
    parsing.save_html("nmc", "nmc-mbbs-list-all", json.dumps(listed, indent=1), ext="json")
    details = all_details()  # addresses fetched in earlier runs are reused
    for d in mbbs(listed):
        cid = str(d["college_id"])
        if cid in details:
            continue
        data = parsing.polite_get(session, NMC_DETAIL.format(int(cid)), headers=JSON_HEADERS).json()["data"]
        details[cid] = {k: data.get(k) for k in DETAIL_FIELDS}
    parsing.save_html("nmc", "nmc-mbbs-college-places", json.dumps(details, indent=1), ext="json")
    return listed, details


def newest(pattern):
    paths = sorted((parsing.RAW_DIR / "nmc").glob(f"*{pattern}*"))
    if not paths:
        raise SystemExit(f"no raw snapshot matching {pattern!r} in raw/nmc")
    return json.loads(gzip.decompress(paths[-1].read_bytes()))


def mbbs(listed):
    return [d for d in listed if d["course_name"] == "M.B.B.S."]


def all_details():
    """Address records from every saved snapshot, newer ones winning."""
    details = {}
    for path in sorted((parsing.RAW_DIR / "nmc").glob("*college-places*")):
        details.update(json.loads(gzip.decompress(path.read_bytes())))
    return details


def build(listed, details):
    rows = []
    for d in mbbs(listed):
        det = details[str(d["college_id"])]
        name, state, address = clean(d["college_name"]), clean(d["state_name"]), clean(det["address"])
        rows.append({"college_name": name, "state": state,
                     "city": town(det["city"], address, name, state), "address_as_listed": address,
                     "management_type": d["management_type"], "inception_year": d["inception_year"] or "",
                     "approved_seat": d["approved_seat"] or "", "source_url": NMC_PAGE})
    return sorted(rows, key=lambda r: (r["state"], r["college_name"], r["address_as_listed"]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--from-raw", action="store_true")
    a = ap.parse_args()
    if a.from_raw:
        listed = newest("list-all")
        details = all_details()
    else:
        listed, details = fetch(parsing.make_session())
    rows = build(listed, details)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "nmc_medical.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, COLUMNS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    print("management types:", dict(Counter(d["management_type"] for d in listed)))
    print(f"nmc_medical.csv: {len(rows)} colleges of {len(listed)} listed; "
          f"{sum(bool(r['city']) for r in rows)} with a city")


if __name__ == "__main__":
    main()
