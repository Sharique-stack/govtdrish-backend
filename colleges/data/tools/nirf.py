"""Read the NIRF ranking pages saved by nirf_fetch.py (colleges/data/raw/nirf/<year>-<category>.html.gz).

Each page's table has one row per institution: id, name (with links and a hidden score table),
city, state, score, rank. Rows whose rank is not a single whole number (such as "101-150") are skipped.
"""
import gzip
import html
import re
from pathlib import Path

BASE = "https://www.nirfindia.org/Rankings/{year}/{category}Ranking.html"
TAIL = re.compile(r"</table></div></td><td>([^<]*)</td><td>([^<]*)</td><td[^>]*>([^<]*)</td><td[^>]*>([^<]*)</td>")


def _text(fragment: str) -> str:
    """The visible name: what comes before the first tag."""
    return html.unescape(re.split(r"<", fragment, maxsplit=1)[0]).strip()


def parse_page(page: str):
    page = re.sub(r"\s*(<|>)\s*", r"\1", page)  # some pages are pretty-printed, some are not
    body = page.split('id="tbl_overall"', 1)
    if len(body) < 2:
        return []
    body = re.split(r'<table id="', body[1], maxsplit=1)[0]  # the overall table only, not the per-measure ones
    rows = []
    for chunk in body.split("<tr><td>IR-")[1:]:
        ident, _, rest = chunk.partition("</td><td>")
        tail = TAIL.search(rest)
        if not tail:
            continue
        city, state, score, rank = (html.unescape(group).strip() for group in tail.groups())
        if not rank.isdigit():
            continue
        rows.append({"id": "IR-" + ident, "name": _text(rest), "city": city, "state": state, "score": score,
                     "rank": int(rank)})
    return rows


def read_all(directory: Path):
    """Every ranked row of every saved page, with its year, list and the page's address."""
    rows = []
    for path in sorted(Path(directory).glob("*-*.html.gz")):
        year, _, category = path.name[: -len(".html.gz")].partition("-")
        if not year.isdigit():
            continue
        list_name = category.capitalize()
        for row in parse_page(gzip.decompress(path.read_bytes()).decode("utf-8", "replace")):
            rows.append({**row, "year": int(year), "list": list_name,
                         "source_url": BASE.format(year=year, category=list_name)})
    return rows


def tidy_name(name: str) -> str:
    return re.sub(r"\s+", " ", name.replace("`", "'")).strip(" ,")


def tidy_city(city: str) -> str:
    """NIRF's city without a trailing district and not in capitals; "" for the form's own placeholder."""
    town = tidy_name(re.sub(r",[^,]*\bdistrict\b.*$", "", city, flags=re.I))
    if town.lower() == "select city":
        return ""
    return town.title() if town.isupper() else town


def loose_key(name: str, places) -> str:
    """A name reduced for matching: lower case, '&' as 'and', no brackets or leading 'the', and no
    trailing place (a comma-separated part, or last words, that are in `places`)."""
    text = re.sub(r"\([^)]*\)", " ", name.lower().replace("&", " and ").replace("`", "'"))
    parts = [part.strip() for part in text.split(",") if part.strip()]
    flat = lambda part: " ".join(re.findall(r"[a-z0-9]+", part))
    while len(parts) > 1 and flat(parts[-1]) in places:
        parts.pop()
    words = flat(" ".join(parts)).split()
    while len(words) > 1 and any(" ".join(words[-n:]) in places for n in (1, 2, 3) if n <= len(words)):
        for n in (3, 2, 1):
            if n < len(words) and " ".join(words[-n:]) in places:
                words = words[:-n]
                break
        else:
            break
    if words and words[0] == "the":
        words = words[1:]
    return " ".join(words)
