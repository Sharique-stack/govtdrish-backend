import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from bihar import eng_city, institution_name  # noqa: E402

# Branch rows as they appear in the UGEAC seat matrix text, numbers cut short.
PURNEA_ROWS = [
    "PURNEA COLLEGE OF ENGG. GOVT. CIVIL ENGG. 60 40 20",
    "PURNEA COLLEGE OF ENGG. GOVT. ELECTRICAL ENGG. 60 40 20",
]


class InstitutionNameTests(unittest.TestCase):
    def test_total_line_abbreviation_does_not_win_over_branch_rows(self):
        self.assertEqual(institution_name("PURNEA COLLEGE", PURNEA_ROWS), "PURNEA COLLEGE OF ENGG.")

    def test_spelling_variant_in_branch_rows_keeps_the_total_line_name(self):
        rows = ["M..C.E. MOTIHARI GOVT. MECHANICAL ENGG. 60 40 20"]
        self.assertEqual(institution_name("M.C.E. MOTIHARI", rows), "M.C.E. MOTIHARI")

    def test_name_starting_with_govt_is_not_split_at_its_first_word(self):
        rows = ["GOVT. ENGG. COLLEGE, BANKA GOVT. CIVIL ENGG. 60 40 20"]
        self.assertEqual(institution_name("GOVT. ENGG. COLLEGE, BANKA", rows), "GOVT. ENGG. COLLEGE, BANKA")


class EngCityTests(unittest.TestCase):
    def test_city_from_full_college_of_engineering_name(self):
        self.assertEqual(eng_city("PURNEA COLLEGE OF ENGG."), "Purnea")


if __name__ == "__main__":
    unittest.main()
