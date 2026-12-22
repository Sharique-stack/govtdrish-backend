"""Fetch JoSAA opening/closing ranks (archive) and the seat matrix.

Usage: python -I josaa.py --year 2025 --out DIR
Writes josaa_orcr.csv and josaa_seats.csv to DIR; gzipped page snapshots go to
colleges/data/raw/josaa/.
"""
import argparse
import csv
import re
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from bs4 import BeautifulSoup  # noqa: E402

import parsing  # noqa: E402

BASE = "https://josaa.admissions.nic.in/applicant/seatmatrix/"
ORCR_URL = BASE + "openingclosingrankarchieve.aspx"
SEATS_URL = BASE + "seatmatrixinfo.aspx"
P = "ctl00$ContentPlaceHolder1$"
INST_TYPES = {"IIT": "IIT", "NIT": "NIT", "3IT": "IIIT", "CFI": "GFTI"}


def clean(text):
    return re.sub(r"\s+", " ", text).strip()


def form_fields(soup):
    """Hidden fields plus the selected value of every select that has options."""
    d = {}
    for i in soup.find_all("input"):
        n = i.get("name")
        if n and i.get("type") not in ("submit", "button", "image", "checkbox", "radio"):
            d[n] = i.get("value", "")
    for sel in soup.find_all("select"):
        o = sel.find("option", selected=True) or sel.find("option")
        if o:
            d[sel["name"]] = o.get("value", "")
    return d


def options(soup, name):
    sel = soup.find("select", {"name": P + name})
    return [(o.get("value"), clean(o.text)) for o in sel.find_all("option")] if sel else []


def postback(session, url, soup, field, value):
    d = form_fields(soup)
    d[P + field] = value
    d["__EVENTTARGET"] = P + field
    d["__EVENTARGUMENT"] = ""
    r = parsing.polite_post(session, url, d, headers={"Referer": url})
    if "ErrMsg.aspx" in r.url:
        raise RuntimeError(f"JoSAA returned its error page after setting {field}={value}")
    return BeautifulSoup(r.text, "html.parser")


def submit(session, url, soup):
    d = form_fields(soup)
    d[P + "btnSubmit"] = "Submit"
    r = parsing.polite_post(session, url, d, headers={"Referer": url})
    if "ErrMsg.aspx" in r.url:
        raise RuntimeError("JoSAA returned its error page on submit")
    return r.text


def institute_types(session, soup):
    """Map institute name -> type, via the type dropdown (the grid has no type column)."""
    out = {}
    for code, label in INST_TYPES.items():
        s = postback(session, ORCR_URL, soup, "ddlInstype", code)
        for val, name in options(s, "ddlInstitute"):
            if val not in ("0", "ALL"):
                out[name] = label
    return out


def fetch_orcr(session, year):
    soup = BeautifulSoup(parsing.polite_get(session, ORCR_URL).text, "html.parser")
    if str(year) not in [v for v, _ in options(soup, "ddlYear")]:
        raise RuntimeError(f"year {year} is not offered in the JoSAA archive")
    soup = postback(session, ORCR_URL, soup, "ddlYear", str(year))
    rounds = [v for v, _ in options(soup, "ddlroundno") if v != "0"]
    rnd = max(rounds, key=int)
    soup = postback(session, ORCR_URL, soup, "ddlroundno", rnd)
    types = institute_types(session, soup)
    soup = postback(session, ORCR_URL, soup, "ddlInstype", "ALL")
    soup = postback(session, ORCR_URL, soup, "ddlInstitute", "ALL")
    soup = postback(session, ORCR_URL, soup, "ddlBranch", "ALL")
    soup = postback(session, ORCR_URL, soup, "ddlSeatType", "ALL")
    html = submit(session, ORCR_URL, soup)
    return html, rnd, types


def parse_orcr(html, rnd, types):
    grid = BeautifulSoup(html, "html.parser").find("table", id="ctl00_ContentPlaceHolder1_GridView1")
    rows, skipped = [], 0
    for tr in grid.find_all("tr")[1:]:
        c = [clean(td.get_text(" ")) for td in tr.find_all("td")]
        if not any(c):
            continue  # an empty trailing row in the grid
        if len(c) != 7:
            raise ValueError(f"unexpected ORCR row: {c}")
        inst, prog, quota, seat, gender, op, cl = c
        row = parsing.build_orcr_row(inst, types.get(inst, ""), prog, quota, seat, gender, op, cl, rnd)
        if row is None:
            skipped += 1
        else:
            rows.append(row)
    return rows, skipped


def fetch_seats(session):
    soup = BeautifulSoup(parsing.polite_get(session, SEATS_URL).text, "html.parser")
    r = parsing.polite_post(session, SEATS_URL, {**form_fields(soup), P + "btnSubmit": "Submit"},
                            headers={"Referer": SEATS_URL})
    if "ErrMsg.aspx" in r.url:
        raise RuntimeError("JoSAA returned its error page for the seat matrix")
    return r.text


def parse_seats(html):
    """Sum 'Seat Capacity' (excluding female supernumerary) per institute + program."""
    soup = BeautifulSoup(html, "html.parser")
    heading = clean(soup.find("h3").get_text(" ")) if soup.find("h3") else ""
    grid = soup.find("table", id="GridView1")
    seats = defaultdict(int)
    footer_total = None
    for tr in grid.find_all("tr", recursive=False) or grid.find("tbody").find_all("tr", recursive=False):
        cells = tr.find_all(["td"], recursive=False)
        if len(cells) != 16:
            continue  # the female-only second row of each pair, or the header rows
        inst, prog = clean(cells[0].get_text(" ")), clean(cells[1].get_text(" "))
        if not inst:  # the "Total Seats" footer row
            footer_total = int(clean(cells[15].get_text(" ")).split()[0])
            continue
        cap = clean(cells[15].get_text(" ")).split()[0]
        seats[(inst, prog)] += int(cap)
    if footer_total != sum(seats.values()):
        raise ValueError(f"seat sum {sum(seats.values())} differs from the page's own total {footer_total}")
    return seats, heading


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--year", type=int, required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    session = parsing.make_session()

    html, rnd, types = fetch_orcr(session, a.year)
    path = parsing.save_html("josaa", f"orcr-{a.year}-round{rnd}", html)
    print("saved", path)
    rows, skipped = parse_orcr(html, rnd, types)
    cols = ["institute", "institute_type", "program", "quota", "seat_type", "gender_pool",
            "opening_rank", "closing_rank", "preparatory", "round", "match_key"]
    with open(out / "josaa_orcr.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, cols)
        w.writeheader()
        w.writerows(rows)
    insts = {r["institute"] for r in rows}
    keys = {parsing.normalize_name(i) for i in insts}
    iit = {k for k in keys if k.startswith("indian institute of technology")}
    # Some NITs carry a person's name first (e.g. "Malaviya National Institute of Technology Jaipur")
    nit = {k for k in keys if "national institute of technology" in k}
    print(f"year {a.year} round {rnd}: {len(rows)} ORCR rows, {len(insts)} institutes; "
          f"IIT={len(iit)} NIT={len(nit)}; untyped institutes: {sorted(i for i in insts if not types.get(i))}")

    shtml = fetch_seats(session)
    spath = parsing.save_html("josaa", "seatmatrix", shtml)
    print("saved", spath)
    seats, heading = parse_seats(shtml)
    with open(out / "josaa_seats.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["institute", "program", "seats", "match_key"])
        for (i, p), n in sorted(seats.items()):
            w.writerow([i, p, n, parsing.match_key(i, p)])
    print(f"mixed preparatory rows skipped: {skipped}")
    orcr_keys = {r["match_key"]: (r["institute"], r["program"]) for r in rows}
    seat_keys = {parsing.match_key(i, p): (i, p) for i, p in seats}
    no_seat = sorted(set(orcr_keys) - set(seat_keys))
    no_orcr = sorted(set(seat_keys) - set(orcr_keys))
    print(f"match keys: {len(orcr_keys)} ORCR, {len(seat_keys)} seat, {len(set(orcr_keys) & set(seat_keys))} in both; "
          f"ORCR without seat row: {len(no_seat)}; seat row without ORCR: {len(no_orcr)}")
    with open(out / "josaa_unmatched.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["side", "institute", "program"])
        for k in no_seat:
            w.writerow(["orcr_only", *orcr_keys[k]])
        for k in no_orcr:
            w.writerow(["seats_only", *seat_keys[k]])
    print(f"seat matrix ({heading}): {len(seats)} institute-program rows, {sum(seats.values())} seats")


if __name__ == "__main__":
    main()
