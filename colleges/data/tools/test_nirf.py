import gzip
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from nirf import loose_key, parse_page, read_all, tidy_city, tidy_name  # noqa: E402

ROW = (
    '<tr><td>{id}</td><td>{name}<div style="float:right;"><a href="https://www.nirfindia.org/nirfpdfcdn/2025/pdf/Engineering/{id}.pdf">pdf</a></div>'
    '<div class="tbl_hidden"><table class="table"><thead><tr><th>TLR (100)</th></tr></thead><tbody><tr><td>95.70</td></tr></tbody></table></div></td>'
    '<td>{city}</td><td>{state}</td><td class="x">{score}</td><td class="y">{rank}</td></tr>'
)
PAGE = (
    "<html><title>NIRF</title><table id=\"tbl_overall\"><thead><tr><th>Institute ID</th></tr></thead><tbody>"
    + ROW.format(id="IR-E-U-0456", name="Indian Institute of Technology Madras", city="Chennai", state="Tamil Nadu", score="88.72", rank="1")
    + ROW.format(id="IR-E-I-1074", name="Indian Institute of Technology Delhi &amp; Co", city="New Delhi", state="Delhi", score="85.0", rank="2")
    + "</tbody></table></html>"
)


class ParsePageTests(unittest.TestCase):
    def test_rows_become_records(self):
        rows = parse_page(PAGE)
        self.assertEqual(len(rows), 2)
        first = rows[0]
        self.assertEqual((first["id"], first["name"], first["city"], first["state"], first["rank"]),
                         ("IR-E-U-0456", "Indian Institute of Technology Madras", "Chennai", "Tamil Nadu", 1))

    def test_the_score_table_inside_a_row_is_not_a_row(self):
        self.assertEqual([r["rank"] for r in parse_page(PAGE)], [1, 2])

    def test_html_entities_are_decoded(self):
        self.assertEqual(parse_page(PAGE)[1]["name"], "Indian Institute of Technology Delhi & Co")

    def test_pretty_printed_pages_parse_the_same(self):
        spaced = PAGE.replace("><", ">\n   <").replace("Technology Madras<", "Technology Madras\n <")
        self.assertEqual([(r["id"], r["name"], r["rank"]) for r in parse_page(spaced)],
                         [(r["id"], r["name"], r["rank"]) for r in parse_page(PAGE)])

    def test_a_page_without_the_table_gives_nothing(self):
        self.assertEqual(parse_page("<html>nothing</html>"), [])

    def test_a_rank_that_is_not_a_whole_number_is_skipped(self):
        page = PAGE.replace(">2</td></tr>", ">101-150</td></tr>")
        self.assertEqual([r["rank"] for r in parse_page(page)], [1])


class ReadAllTests(unittest.TestCase):
    def test_files_give_year_list_and_source_url(self):
        with tempfile.TemporaryDirectory() as tmp:
            with gzip.open(Path(tmp) / "2025-engineering.html.gz", "wb") as f:
                f.write(PAGE.encode())
            rows = read_all(Path(tmp))
        self.assertEqual({(r["year"], r["list"]) for r in rows}, {(2025, "Engineering")})
        self.assertEqual(rows[0]["source_url"], "https://www.nirfindia.org/Rankings/2025/EngineeringRanking.html")


class LooseKeyTests(unittest.TestCase):
    def test_spelling_and_a_trailing_place_do_not_matter(self):
        a = loose_key("Central University of Rajasthan", {"rajasthan", "kishangarh"})
        b = loose_key("Central University of Rajasthan, Rajasthan", {"rajasthan", "kishangarh"})
        self.assertEqual(a, b)
        self.assertEqual(loose_key("Manipal Institute of Technology, Manipal", {"manipal"}), loose_key("Manipal Institute of Technology", {"manipal"}))
        self.assertEqual(loose_key("Malaviya National Institute of Technology Jaipur", {"jaipur"}),
                         loose_key("Malaviya National Institute of Technology", {"jaipur"}))

    def test_ampersands_brackets_and_the(self):
        self.assertEqual(loose_key("The Xyz Institute (Autonomous) & Co", set()), loose_key("Xyz Institute and Co", set()))

    def test_different_names_stay_different(self):
        self.assertNotEqual(loose_key("University of Kashmir", {"jammu and kashmir"}), loose_key("Central University of Kashmir", {"jammu and kashmir"}))
        self.assertNotEqual(loose_key("Sri Ramakrishna College of Arts and Science", set()),
                            loose_key("Sri Ramakrishna College of Arts and Science for Women", set()))

    def test_a_name_that_is_only_a_place_is_kept(self):
        self.assertEqual(loose_key("Manipal", {"manipal"}), "manipal")


class TidyCityTests(unittest.TestCase):
    def test_capitals_districts_and_the_placeholder(self):
        self.assertEqual(tidy_city("PUDUCHERRY"), "Puducherry")
        self.assertEqual(tidy_city("Kelambakkam, Chengalpattu District"), "Kelambakkam")
        self.assertEqual(tidy_city("Select City"), "")
        self.assertEqual(tidy_city("New Delhi"), "New Delhi")


class TidyNameTests(unittest.TestCase):
    def test_spaces_and_backticks(self):
        self.assertEqual(tidy_name("Birla Institute of Technology  & Science -Pilani"), "Birla Institute of Technology & Science -Pilani")
        self.assertEqual(tidy_name("St. Xavier`s College"), "St. Xavier's College")


if __name__ == "__main__":
    unittest.main()
