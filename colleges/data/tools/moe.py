"""The Ministry of Education's list of all colleges (AISHE), from data.gov.in.

Usage: DATA_GOV_API_KEY=... python -I moe.py [--resource UUID] [--name SLUG]
The dataset lists, for every college: university, college name, college type, state and
district. data.gov.in wants a free API key in the request address (api-key=...), read here
from the DATA_GOV_API_KEY environment variable and never written to disk or printed.
Saves the whole list gzipped to colleges/data/raw/moe/ for assemble.py to read.
"""
import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import parsing  # noqa: E402

API = "https://api.data.gov.in/resource/{}"
RESOURCES = {
    # "List of all colleges - 2012-2013", Ministry of Education
    "all-colleges-2012-13": "44bea382-c525-4740-8a07-04bd20a99b52",
}
PAGE_SIZE = 1000


def fetch_all(get_page, page_size=PAGE_SIZE):
    """Every record of a resource. get_page(offset, limit) returns the API's JSON for one page."""
    records, offset, total = [], 0, None
    while total is None or offset < total:
        body = get_page(offset, page_size)
        total = int(body["total"])
        batch = body["records"]
        if not batch:
            break
        records += batch
        offset += page_size
    if len(records) != total:
        raise RuntimeError(f"fetched {len(records)} records; the API reports {total}")
    return records


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", default="all-colleges-2012-13", choices=sorted(RESOURCES))
    a = ap.parse_args()
    key = os.environ.get("DATA_GOV_API_KEY")
    if not key:
        raise SystemExit("set DATA_GOV_API_KEY to your data.gov.in API key")
    session = parsing.make_session()
    url = API.format(RESOURCES[a.name])

    def get_page(offset, limit):
        params = {"api-key": key, "format": "json", "offset": offset, "limit": limit}
        return parsing.polite_get(session, url, params=params).json()

    records = fetch_all(get_page)
    path = parsing.save_html("moe", a.name, json.dumps(records, ensure_ascii=False), ext="json")
    print(f"{len(records)} records saved to {path.relative_to(parsing.RAW_DIR.parent.parent.parent)}")


if __name__ == "__main__":
    main()
