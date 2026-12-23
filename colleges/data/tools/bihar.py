"""Government engineering and medical colleges of Bihar, from official sources.

Usage: python -I bihar.py --out DIR
Engineering: BCECEB UGEAC-2026 seat matrix PDF (bceceboard.bihar.gov.in).
Medical:     NMC list of colleges teaching MBBS (nmc.org.in), government-managed
             colleges in Bihar, plus the government dental college in the BCECEB
             UGMAC-2026 seat matrix (the NMC list has no dental colleges).
Writes bihar_engineering.csv and bihar_medical.csv (name, city, seats,
ownership_as_listed, source_url; the medical file also has address_as_listed,
and its NMC rows have no city because NMC's city field is unreliable) to DIR. Downloads are kept under
colleges/data/raw/bihar/ (PDFs as downloaded; NMC JSON gzipped, with the
principal/contact details of the per-college response left out).
"""
import argparse
import csv
import json
import re
import sys
from collections import Counter
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import pdfplumber  # noqa: E402

import parsing  # noqa: E402

BCECEB = "https://bceceboard.bihar.gov.in/"
UGEAC_PDF = BCECEB + "pdf_Seat/UGEAC26_SM.pdf"
UGMAC_PDF = BCECEB + "pdf_Seat/UGMAC26_SM_R1.pdf"
NMC_LIST = "https://nmc.org.in/college-courses/list"
NMC_DETAIL = "https://nmc.org.in/college-courses/detail/{}"
NMC_PAGE = "https://nmc.org.in/page/information-desk-for-students-to-study-in-india-list-of-college-teaching-mbbs"
MAX_PDF_BYTES = 10 * 1024 * 1024
JSON_HEADERS = {"Accept": "application/json", "X-Requested-With": "XMLHttpRequest"}


def download_pdf(session, url):
    r = parsing.polite_get(session, url)
    if len(r.content) > MAX_PDF_BYTES:
        raise RuntimeError(f"{url} is over 10 MB; record the URL instead of storing it")
    path = parsing.RAW_DIR / "bihar" / f"{date.today().isoformat()}-{url.rsplit('/', 1)[-1]}"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(r.content)
    return path


def pdf_lines(path, pages=None):
    out = []
    with pdfplumber.open(path) as pdf:
        for pg in pdf.pages:
            if pages is None or pg.page_number in pages:
                out += (pg.extract_text() or "").split("\n")
    return out


def clean(text):
    return re.sub(r"\s+", " ", text or "").strip()


def eng_city(name):
    """City from a name as BCECEB writes it ('GOVT. ENGG. COLLEGE, BANKA', 'B.C.E. BHAGALPUR', ...)."""
    n = clean(name)
    if "," in n:
        return n.rsplit(",", 1)[1].strip().title()
    m = re.match(r"(?i)^(?:GOVT\.?\s+)?ENGG\.?\s*COLLEGE(?:\s+OF)?\s+(.+)$", n)
    if m:
        return m.group(1).strip().title()
    m = re.match(r"(?i)^(.+?)\s+COLLEGE(?:\s+OF\s+ENGG\.?)?$", n)
    if m:
        return m.group(1).strip().title()
    if "." in n:
        return re.split(r"[.\s]+", n)[-1].title()
    return ""


def institution_name(total_name, block_lines):
    """The institution's name, given its "Total" line's name and the branch rows above that line.

    Some total lines shorten the name ("PURNEA COLLEGE" for "PURNEA COLLEGE OF ENGG."), so the
    branch rows' name wins when it extends the total line's. Other differences between the two
    are typos or line wraps in the branch rows, and the total line's spelling is kept.
    """
    names = Counter(m[1] for line in block_lines if (m := re.match(r"^(.+?)\s+GOVT\.\s", line)))
    if names:
        branch = clean(names.most_common(1)[0][0])
        if branch.startswith(total_name + " "):
            return branch
    return total_name


def parse_engineering(path):
    """One row per institution from the numbered institution-total lines (pages 1-12).

    The PDF's text is untidy (wrapped names, a missing 'Total' word on one line),
    so a total line is recognised by its numbers instead: serial number, name,
    total seats, then open seats = 2/3 and female seats = 1/3 of the total.
    The sum is checked against the page's own grand total, and every institution
    is checked to be typed "GOVT." in the Type column.
    Pages 13-14 (a women's institute with no ownership stated, and a dairy
    institute) are left out because the source does not say who owns them.
    """
    pat = re.compile(r"^(?P<sl>\d{1,2})\s+(?P<name>.+?)\s*(?:Total|TOTAL)?\.?\s+(?P<n>\d+)\s+(?P<open>\d+)\s+(?P<fem>\d+)\s")
    rows, prev, grand, block = [], "", None, []
    for line in pdf_lines(path, pages=range(1, 12)):
        m = pat.match(line)
        if m and int(m["open"]) * 3 == int(m["n"]) * 2 and int(m["fem"]) * 3 == int(m["n"]):
            name = clean(m["name"])
            if re.search(r"(?i)^ENGG\s*COLLEGE", name) and prev and not re.search(r"\d", prev):
                name = clean(prev + " " + name)  # the name wrapped onto the line above
            name = re.sub(r"(?i)\s*Total\.?$", "", name).strip(" .")
            name, block = institution_name(name, block), []
            rows.append({"sl": int(m["sl"]), "name": name, "seats": int(m["n"])})
        g = re.match(r"^Total\s+(\d+)\s", line)
        if g and not grand:
            grand = int(g[1])
        prev = line
        block.append(line)
    # CIPET is on its own page, with no serial number on its total line
    for line in pdf_lines(path, pages=[12]):
        c = re.match(r"^(?P<name>CIPET:.+?)\s+TOTAL\s+(?P<n>\d+)\s", line)
        if c:
            rows.append({"sl": None, "name": clean(c["name"]), "seats": int(c["n"])})
    numbered = [r["sl"] for r in rows if r["sl"]]
    if numbered != list(range(1, len(numbered) + 1)):
        raise ValueError(f"institution serial numbers are not 1..n: {numbered}")
    main_total = sum(r["seats"] for r in rows if r["sl"])
    if main_total != grand:
        raise ValueError(f"institution totals sum to {main_total}; the page's grand total is {grand}")
    types = set()
    with pdfplumber.open(path) as pdf:
        for pg in pdf.pages[:12]:
            for table in pg.extract_tables():
                types |= {clean(r[2]) for r in table[3:] if len(r) > 3 and r[1] and r[2] and not clean(r[2]).isdigit()}
    if types != {"GOVT."}:
        raise ValueError(f"Type column holds {types!r}; expected only 'GOVT.'")
    return [{"name": r["name"], "city": eng_city(r["name"]), "seats": r["seats"],
             "ownership_as_listed": "GOVT.", "source_url": UGEAC_PDF} for r in rows]


def parse_dental(path):
    """Government dental college(s) on page 1 of the UGMAC seat matrix."""
    pat = re.compile(r"^(?P<inst>.+?)\s+B\.D\.S\.\s+(?P<n>\d+)\s+\d+\s")
    rows = []
    for line in pdf_lines(path, pages=[1]):
        m = pat.match(line)
        if m:
            name = clean(m["inst"])
            rows.append({"name": name, "city": re.split(r"[.\s]+", name)[-1].title(), "seats": int(m["n"]),
                         "ownership_as_listed": "Govt", "source_url": UGMAC_PDF})
    return rows


def fetch_nmc_bihar(session):
    r = parsing.polite_get(session, NMC_LIST, params={"page": 1, "per_page": 100, "search": "Bihar"},
                           headers=JSON_HEADERS)
    j = r.json()
    if j["pagination"]["last_page"] != 1:
        raise RuntimeError("NMC list has more than one page; raise per_page")
    parsing.save_html("bihar", "nmc-mbbs-search-bihar", r.text, ext="json")
    colleges = [d for d in j["data"] if d["state_name"] == "Bihar" and d["course_name"] == "M.B.B.S."
                and d["management_type"] == "Government"]
    rows, details = [], []
    for d in colleges:
        det = parsing.polite_get(session, NMC_DETAIL.format(d["college_id"]), headers=JSON_HEADERS).json()["data"]
        # keep the place details only; the response also carries named officials' phone numbers and emails
        details.append({k: det.get(k) for k in ("id", "college_code", "college_name", "management_type",
                                                "state_name", "address", "city", "pincode")})
        # NMC's own "city" field is free text (it holds street names such as "Ashok Rajpath"), so city is
        # left blank here and the address as NMC lists it is kept for whoever merges this file.
        rows.append({"name": clean(d["college_name"]), "city": "", "seats": d["approved_seat"],
                     "ownership_as_listed": d["management_type"], "source_url": NMC_PAGE,
                     "address_as_listed": clean(det["address"])})
    parsing.save_html("bihar", "nmc-mbbs-bihar-government-college-places", json.dumps(details, indent=1), ext="json")
    return rows


def write(path, rows, extra=()):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, ["name", "city", "seats", "ownership_as_listed", "source_url", *extra], restval="")
        w.writeheader()
        w.writerows(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    session = parsing.make_session()

    eng_pdf = download_pdf(session, UGEAC_PDF)
    eng = parse_engineering(eng_pdf)
    write(out / "bihar_engineering.csv", eng)
    print(f"bihar_engineering.csv: {len(eng)} government colleges, {sum(r['seats'] for r in eng)} seats ({eng_pdf.name})")

    med_pdf = download_pdf(session, UGMAC_PDF)
    nmc = fetch_nmc_bihar(session)
    dental = parse_dental(med_pdf)
    write(out / "bihar_medical.csv", nmc + dental, extra=["address_as_listed"])
    print(f"bihar_medical.csv: {len(nmc)} government MBBS colleges (NMC) + {len(dental)} government dental (BCECEB {med_pdf.name})")


if __name__ == "__main__":
    main()
