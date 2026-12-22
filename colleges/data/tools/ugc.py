"""Fetch the UGC list of universities (central, state, private, deemed).

Usage: python -I ugc.py --out DIR
The page https://www.ugc.gov.in/universitydetails/university fills its table from
a JSON endpoint; we read that endpoint and keep a gzipped copy of each response
in colleges/data/raw/ugc/. Writes ugc_universities.csv (name, state, category).
"""
import argparse
import csv
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import parsing  # noqa: E402

PAGE = "https://www.ugc.gov.in/universitydetails/university"
ENDPOINT = "https://www.ugc.gov.in/universitydetails/Getuniversity_details"
CATEGORIES = {1: "Central", 2: "State", 3: "State Private", 4: "Deemed"}


def clean(text):
    return re.sub(r"\s+", " ", text or "").strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    session = parsing.make_session()
    rows = []
    for type_id, category in CATEGORIES.items():
        r = parsing.polite_get(session, ENDPOINT, params={"unitypeID": type_id},
                               headers={"X-Requested-With": "XMLHttpRequest", "Referer": PAGE})
        path = parsing.save_html("ugc", f"universities-{category.lower().replace(' ', '-')}", r.text, ext="json")
        items = r.json()["List"]
        print(f"{category}: {len(items)} universities ({path.name})")
        for it in items:
            rows.append({"name": clean(it["uni_name"]), "state": clean(it["state"]), "category": category})
    names = [(r["name"], r["state"]) for r in rows]
    if len(set(names)) != len(names):
        print("warning: duplicate (name, state) pairs in the source list")
    with open(out / "ugc_universities.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, ["name", "state", "category"])
        w.writeheader()
        w.writerows(sorted(rows, key=lambda r: (r["category"], r["state"], r["name"])))
    print(f"wrote {len(rows)} rows to ugc_universities.csv")


if __name__ == "__main__":
    main()
