import sys
import unittest
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from parsing import (  # noqa: E402
    academic_year, normalize_gender, normalize_name, parse_duration_years, parse_rank,
)


class ParsingTests(unittest.TestCase):
    def test_preparatory_rank(self): self.assertEqual(parse_rank("1234P"), (1234, True))
    def test_plain_rank(self): self.assertEqual(parse_rank(" 5012 "), (5012, False))
    def test_whole_number_rank_written_with_decimal(self): self.assertEqual(parse_rank("1002085.0"), (1002085, False))
    def test_josaa_female_label(self): self.assertEqual(normalize_gender("Female-only (including Supernumerary)"), "Female-only")
    def test_josaa_neutral_label(self): self.assertEqual(normalize_gender("Gender-Neutral"), "Gender-Neutral")

    def test_duration_from_program(self):
        self.assertEqual(parse_duration_years("Computer Science and Engineering (4 Years, Bachelor of Technology)"), Decimal("4"))
        self.assertIsNone(parse_duration_years("Architecture"))

    def test_abbreviations_match_full_names(self):
        self.assertEqual(normalize_name("IIT (BHU) Varanasi"), normalize_name("Indian Institute of Technology (BHU) Varanasi"))
        self.assertEqual(normalize_name("NIT Patna"), normalize_name("National Institute of Technology, Patna"))

    def test_academic_year(self): self.assertEqual(academic_year(2025), "2025-26")


if __name__ == "__main__":
    unittest.main()
