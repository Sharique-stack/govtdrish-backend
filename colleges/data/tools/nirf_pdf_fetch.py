"""Save the data NIRF publishes for each ranked college (students, placements, median salary).

NIRF's site refuses requests from cloud servers, so run this on your own computer:

    pip install playwright pdfplumber
    playwright install chromium
    python colleges/data/tools/nirf_pdf_fetch.py --limit 5     # a quick try
    python colleges/data/tools/nirf_pdf_fetch.py               # the rest, about an hour

The links come from the ranking pages already saved in colleges/data/raw/nirf/. A Chromium window
opens NIRF's ranking page and downloads one PDF every few seconds. The text and tables of each PDF
are saved as colleges/data/raw/nirf-details/<year>/<list>/<id>.json.gz (a few KB each); commit and
push that folder. The PDFs themselves are large: they stay in the nirf-pdfs folder in your home
directory and are not committed.

Stop it at any time with Ctrl+C. Run it again and it goes on where it stopped.
"""
import argparse
import base64
import gzip
import io
import json
import re
import sys
import time
from datetime import date
from pathlib import Path

RAW = Path(__file__).resolve().parent.parent / "raw"
PAGES = RAW / "nirf"
OUT = RAW / "nirf-details"
PDFS = Path.home() / "nirf-pdfs"
RANKING_PAGE = "https://www.nirfindia.org/Rankings/{year}/{category}Ranking.html"
LINK = re.compile(r'href="(https://www\.nirfindia\.org/nirfpdfcdn/(\d{4})/pdf/([A-Za-z]+)/(IR-[A-Z0-9-]+)\.pdf)"')
PAUSE_SECONDS = 4
STOP_AFTER = 5  # failures in a row: the site is refusing or down, so do not keep asking

# Runs inside the ranking page, so the request is the one a click on the PDF icon makes.
DOWNLOAD = """async (url) => {
  const response = await fetch(url);
  if (!response.ok) return { status: response.status };
  const bytes = new Uint8Array(await response.arrayBuffer());
  let text = "";
  for (let i = 0; i < bytes.length; i += 32768) text += String.fromCharCode(...bytes.subarray(i, i + 32768));
  return { status: response.status, data: btoa(text) };
}"""


def find_links(directory: Path) -> list:
    """(url, year, list, id) for every PDF the newest saved ranking pages link to, each once."""
    paths = sorted(directory.glob("*-*.html.gz"))
    if not paths:
        return []
    newest = max(path.name[:4] for path in paths)
    found = {}
    for path in paths:
        if path.name.startswith(newest):
            for match in LINK.finditer(gzip.decompress(path.read_bytes()).decode("utf-8", "replace")):
                found.setdefault(match.group(1), match.groups())
    return list(found.values())


def read_pdf(data: bytes) -> list:
    """The text and tables of each page."""
    import pdfplumber

    with pdfplumber.open(io.BytesIO(data)) as pdf:
        return [{"text": page.extract_text() or "", "tables": page.extract_tables()} for page in pdf.pages]


def save_json(path: Path, record: dict) -> None:
    """Write to a temporary name first, so a stopped run never leaves half a file behind."""
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(path.name + ".part")
    with open(partial, "wb") as raw, gzip.GzipFile(filename="", fileobj=raw, mode="wb", mtime=0) as f:
        f.write(json.dumps(record, ensure_ascii=False).encode("utf-8"))
    partial.replace(path)


def fetch_all(page, links, out: Path, pdfs: Path, pause: float) -> list:
    """Fetch and save every link; returns the ones that failed as (url, reason)."""
    failures, in_a_row = [], 0
    for number, (url, year, category, code) in enumerate(links, 1):
        try:
            result = page.evaluate(DOWNLOAD, url)
            if "data" not in result:
                raise RuntimeError(f"the site answered {result['status']}")
            data = base64.b64decode(result["data"])
            if not data.startswith(b"%PDF"):
                raise RuntimeError("the answer is not a PDF")
            local = pdfs / year / category / f"{code}.pdf"
            local.parent.mkdir(parents=True, exist_ok=True)
            local.write_bytes(data)
            pages = read_pdf(data)
            save_json(out / year / category / f"{code}.json.gz",
                      {"id": code, "list": category, "year": int(year), "source_url": url,
                       "retrieved": date.today().isoformat(), "pages": pages})
            note = "" if any(p["text"].strip() for p in pages) else "  (no readable text: a scanned PDF?)"
            print(f"  {number}/{len(links)} {category} {code}: saved{note}", flush=True)
            in_a_row = 0
        except Exception as error:  # keep going; report at the end
            failures.append((url, str(error)))
            in_a_row += 1
            print(f"  {number}/{len(links)} {category} {code}: FAILED ({error})", flush=True)
            if in_a_row == STOP_AFTER:
                print(f"{STOP_AFTER} failures in a row, so stopping here. Wait an hour and run it again.")
                break
        time.sleep(pause)
    return failures


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=None, help="stop after this many PDFs")
    args = ap.parse_args()
    try:
        import pdfplumber  # noqa: F401
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("Install first:  pip install playwright pdfplumber   then   playwright install chromium")
        return 1

    links = find_links(PAGES)
    if not links:
        print(f"No saved ranking pages in {PAGES}. Run nirf_fetch.py first.")
        return 1
    todo = [link for link in links if not (OUT / link[1] / link[2] / f"{link[3]}.json.gz").exists()]
    print(f"{len(links)} PDFs listed, {len(links) - len(todo)} already saved.")
    todo = todo[: args.limit]
    if not todo:
        print("Nothing left to do.")
        return 0
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)
        page = browser.new_page()
        response = page.goto(RANKING_PAGE.format(year=todo[0][1], category=todo[0][2]), wait_until="domcontentloaded")
        if not response or not response.ok:
            print("NIRF's ranking page did not open. Check that nirfindia.org opens in your browser, then try again.")
            browser.close()
            return 1
        try:
            failures = fetch_all(page, todo, OUT, PDFS, PAUSE_SECONDS)
        except KeyboardInterrupt:
            print("\nStopped. Run it again to go on from here.")
            return 130
        browser.close()
    if failures:
        print(f"{len(failures)} failed. Run the script again to retry them.")
        return 2
    print(f"Done. Now commit and push {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
