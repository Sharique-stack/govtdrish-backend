import contextlib
import gzip
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import nirf_pdf_fetch as fetch  # noqa: E402

BASE = "https://www.nirfindia.org/nirfpdfcdn/{}/pdf/{}/{}.pdf"


class FakePage:
    def __init__(self, answers):
        self.answers, self.asked = answers, []

    def evaluate(self, _script, url):
        self.asked.append(url)
        return self.answers(url)


class FindLinksTests(unittest.TestCase):
    def test_newest_year_only_each_pdf_once(self):
        with tempfile.TemporaryDirectory() as name:
            for year in ("2024", "2025"):
                link = f'<a href="{BASE.format(year, "Law", "IR-L-U-0238")}">'
                (Path(name) / f"{year}-law.html.gz").write_bytes(gzip.compress((link * 2).encode()))
            self.assertEqual(fetch.find_links(Path(name)),
                             [(BASE.format("2025", "Law", "IR-L-U-0238"), "2025", "Law", "IR-L-U-0238")])

    def test_the_saved_pages_link_to_a_pdf_for_every_ranked_row(self):
        self.assertEqual(len(fetch.find_links(fetch.PAGES)), 590)


class FetchAllTests(unittest.TestCase):
    def run_fetch(self, answers, count):
        links = [(BASE.format("2025", "Law", f"IR-L-U-{n}"), "2025", "Law", f"IR-L-U-{n}") for n in range(count)]
        page = FakePage(answers)
        with tempfile.TemporaryDirectory() as name, contextlib.redirect_stdout(io.StringIO()), \
                mock.patch.object(fetch, "read_pdf", return_value=[{"text": "x", "tables": []}]):
            out = Path(name) / "out"
            failures = fetch.fetch_all(page, links, out, Path(name) / "pdfs", 0)
            saved = {p.name: json.loads(gzip.decompress(p.read_bytes())) for p in out.rglob("*.json.gz")}
        return page, failures, saved

    def test_a_pdf_is_saved_with_its_source(self):
        _, failures, saved = self.run_fetch(lambda url: {"status": 200, "data": "JVBERi0xLjQ="}, 1)
        self.assertEqual(failures, [])
        record = saved["IR-L-U-0.json.gz"]
        self.assertEqual((record["id"], record["list"], record["year"]), ("IR-L-U-0", "Law", 2025))
        self.assertTrue(record["source_url"].endswith("/2025/pdf/Law/IR-L-U-0.pdf"))

    def test_an_error_page_is_not_saved_as_a_pdf(self):
        _, failures, saved = self.run_fetch(lambda url: {"status": 200, "data": "PGh0bWw+"}, 1)
        self.assertEqual((len(failures), saved), (1, {}))

    def test_it_stops_when_the_site_keeps_refusing(self):
        page, failures, _ = self.run_fetch(lambda url: {"status": 403}, 50)
        self.assertEqual((len(page.asked), len(failures)), (fetch.STOP_AFTER, fetch.STOP_AFTER))


if __name__ == "__main__":
    unittest.main()
