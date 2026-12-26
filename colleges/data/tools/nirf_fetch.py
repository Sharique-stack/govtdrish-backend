"""Save NIRF's ranking pages with a real browser, for assemble.py to read later.

NIRF's site refuses requests from cloud servers, so run this on your own computer:

    pip install playwright
    playwright install chromium
    python colleges/data/tools/nirf_fetch.py            # the latest year
    python colleges/data/tools/nirf_fetch.py --year 2024

It opens the seven ranking pages in a visible Chromium window (a person-like visit, one page
every few seconds), waits for each table, and saves the page as
colleges/data/raw/nirf/<year>-<category>.html.gz. Then commit and push colleges/data/raw/nirf/
(or upload the folder on GitHub) and tell Claude: the files are read from there.

Only the pages themselves are saved: no logins, no cookies.
"""
import argparse
import gzip
import sys
import time
from datetime import date
from pathlib import Path

CATEGORIES = ("Engineering", "Management", "Medical", "Pharmacy", "Law", "University", "College")
URL = "https://www.nirfindia.org/Rankings/{year}/{category}Ranking.html"
OUT = Path(__file__).resolve().parent.parent / "raw" / "nirf"
PAUSE_SECONDS = 4


def save(path: Path, html: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", mtime=0) as f:
        f.write(html.encode("utf-8"))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--year", type=int, default=None, help="ranking year; default: the latest that opens")
    args = ap.parse_args()

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("Install first:  pip install playwright   then   playwright install chromium")
        return 1

    years = [args.year] if args.year else list(range(date.today().year, date.today().year - 3, -1))
    failures = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)
        page = browser.new_page()
        year = None
        for candidate in years:  # the newest year whose first page opens
            response = page.goto(URL.format(year=candidate, category=CATEGORIES[0]), wait_until="domcontentloaded")
            if response and response.ok:
                year = candidate
                break
        if year is None:
            print(f"No NIRF ranking page opened for {years}. Open nirfindia.org > Rankings in your browser to see which years exist.")
            browser.close()
            return 1
        print(f"Using ranking year {year}")
        for category in CATEGORIES:
            url = URL.format(year=year, category=category)
            try:
                page.goto(url, wait_until="networkidle", timeout=60_000)
                page.wait_for_selector("table tbody tr", timeout=30_000)
                # Some pages page their table; show every row when a length selector is there.
                length = page.query_selector("select[name$='_length']")
                if length:
                    length.select_option(value="-1" if page.query_selector("select[name$='_length'] option[value='-1']") else "100")
                    time.sleep(1)
                rows = len(page.query_selector_all("table tbody tr"))
                save(OUT / f"{year}-{category.lower()}.html.gz", page.content())
                print(f"  {category}: saved ({rows} table rows)")
            except Exception as error:  # keep going; report at the end
                failures.append(category)
                print(f"  {category}: FAILED ({error})")
            time.sleep(PAUSE_SECONDS)
        browser.close()
    if failures:
        print("Failed:", ", ".join(failures), "- open those pages by hand and use Ctrl+S (Webpage, HTML only).")
        return 2
    print(f"Done. Files are in {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
