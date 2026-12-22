"""Shared parsing and fetching helpers for the official-source scripts."""
import gzip
import re
import time
from datetime import date
from decimal import Decimal
from pathlib import Path

RAW_DIR = Path(__file__).resolve().parent.parent / "raw"
USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"
TIMEOUT = 60
DELAY = 1.0

_PREFIXES = {
    "iiit": "indian institute of information technology",
    "iiest": "indian institute of engineering science and technology",
    "iit": "indian institute of technology",
    "nit": "national institute of technology",
}


def parse_rank(text):
    """'1234P' -> (1234, True); ' 5012 ' -> (5012, False)."""
    # JoSAA sometimes writes a whole-number rank as "1002085.0"
    m = re.fullmatch(r"(\d+)(?:\.0+)?\s*(P?)", str(text).strip(), re.I)
    if not m:
        raise ValueError(f"not a rank: {text!r}")
    return int(m.group(1)), bool(m.group(2))


def normalize_gender(text):
    t = str(text).strip().lower()
    if t.startswith("female"):
        return "Female-only"
    if t.startswith("gender-neutral") or t.startswith("gender neutral"):
        return "Gender-Neutral"
    raise ValueError(f"unknown gender pool: {text!r}")


def parse_duration_years(program):
    m = re.search(r"\(\s*(\d+(?:\.\d+)?)\s*years?\b", str(program), re.I)
    return Decimal(m.group(1)) if m else None


def normalize_name(name):
    s = str(name).lower().replace("&", " and ")
    s = re.sub(r"[^\w\s]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    first, _, rest = s.partition(" ")
    if first in _PREFIXES and rest:
        s = f"{_PREFIXES[first]} {rest}"
    return s


def normalize_program(program):
    """Matching key for a programme name: lowercase, '&' -> 'and', no punctuation, single spaces."""
    s = str(program).lower().replace("&", " and ")
    s = re.sub(r"[^\w\s]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def match_key(institute, program):
    return f"{normalize_name(institute)}|{normalize_program(program)}"


def build_orcr_row(institute, institute_type, program, quota, seat_type, gender, opening, closing, rnd):
    """Turn one JoSAA grid row into a CSV row, or None if it mixes preparatory and plain ranks.

    Plain and "P" (preparatory) ranks come from different lists, so a pair that mixes them
    is not a range and is skipped. An emitted row must have opening <= closing.
    """
    o, o_prep = parse_rank(opening)
    c, c_prep = parse_rank(closing)
    if o_prep != c_prep:
        return None
    if o > c:
        raise ValueError(f"opening rank {o} is above closing rank {c}: {institute} / {program} / {seat_type}")
    return {
        "institute": institute, "institute_type": institute_type, "program": program,
        "quota": quota, "seat_type": seat_type, "gender_pool": normalize_gender(gender),
        "opening_rank": o, "closing_rank": c, "preparatory": "true" if o_prep else "false", "round": rnd,
        "match_key": match_key(institute, program),
    }


def academic_year(year):
    return f"{year}-{str(year + 1)[-2:]}"


# ---- fetching and snapshots (shared by the scripts) ----

def make_session():
    import requests
    s = requests.Session()
    s.headers["User-Agent"] = USER_AGENT
    return s


def polite_get(session, url, **kw):
    time.sleep(DELAY)
    r = session.get(url, timeout=TIMEOUT, **kw)
    r.raise_for_status()
    return r


def polite_post(session, url, data, **kw):
    time.sleep(DELAY)
    r = session.post(url, data=data, timeout=TIMEOUT, **kw)
    r.raise_for_status()
    return r


def save_html(source, name, html, ext="html"):
    """Save gzipped text to raw/<source>/<today>-<name>.<ext>.gz; returns the path."""
    d = RAW_DIR / source
    d.mkdir(parents=True, exist_ok=True)
    path = d / f"{date.today().isoformat()}-{name}.{ext}.gz"
    data = html.encode("utf-8") if isinstance(html, str) else html
    with open(path, "wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", mtime=0) as f:
        f.write(data)
    return path
