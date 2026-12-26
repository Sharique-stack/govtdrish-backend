"""India Post's pin-code directory, for confirming a town named in an address.

Usage: python -I postal.py --work DIR
Reads nmc_medical.csv and the UGC snapshots, collects the pin codes of colleges that have no
city yet, asks api.postalpincode.in for each (India Post data), and saves them gzipped to
colleges/data/raw/postal/. assemble.py reads that snapshot only to confirm a town it found
in the address; no city is ever taken from the pin alone.
"""
import argparse
import csv
import gzip
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import parsing  # noqa: E402
from places import canonical_state, city_from_address, find_pin  # noqa: E402

URL = "https://api.postalpincode.in/pincode/{}"
KEEP = ("Name", "District", "Division", "Region", "Block", "State")


def pins_needed(work):
    pins = set()
    for row in csv.DictReader(open(Path(work) / "nmc_medical.csv", encoding="utf-8")):
        if not row["city"]:
            pins.add(find_pin(row["address_as_listed"]))
    for path in sorted((parsing.RAW_DIR / "ugc").glob("*.json.gz")):
        for record in json.loads(gzip.decompress(path.read_bytes()))["List"]:
            if city_from_address(record.get("address") or "", canonical_state(record["state"])):
                continue
            pins.add(find_pin(str(record.get("Zip") or "")) or find_pin(record.get("address") or ""))
    pins.discard("")
    return sorted(pins)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", required=True)
    a = ap.parse_args()
    session = parsing.make_session()
    found = {}
    for pin in pins_needed(a.work):
        body = parsing.polite_get(session, URL.format(pin)).json()
        offices = (body[0].get("PostOffice") if body else None) or []
        if offices:
            found[pin] = [{k: o.get(k) for k in KEEP} for o in offices]
    parsing.save_html("postal", "pincodes", json.dumps(found, indent=1), ext="json")
    print(f"{len(found)} pin codes found")


if __name__ == "__main__":
    main()
