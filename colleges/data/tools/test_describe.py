import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from describe import TYPE_PHRASES, describe  # noqa: E402


class DescribeTests(unittest.TestCase):
    def test_full_sentence_with_ranking(self):
        self.assertEqual(describe("Test Institute of Technology", "IIT", "Government", "Patna", "Bihar", 1990, ("Engineering", 2025, 12)),
            "Test Institute of Technology is an Indian Institute of Technology in Patna, Bihar, established in 1990. "
            "It is ranked 12 in NIRF Engineering 2025.")
    def test_ownership_prefix_and_missing_year(self):
        self.assertEqual(describe("Test Medical College", "Medical college", "Government", "Gaya", "Bihar", None, None),
            "Test Medical College is a government medical college in Gaya, Bihar.")
    def test_missing_type_drops_the_clause(self):
        self.assertEqual(describe("Test College", "", "Private", "Delhi", "Delhi", 1965, None),
            "Test College is in Delhi, Delhi, established in 1965.")
    def test_no_banned_words_for_any_type(self):
        for institution_type in TYPE_PHRASES:
            text = describe("X", institution_type, "Private", "Patna", "Bihar", 2000, ("College", 2025, 1)).lower()
            self.assertFalse({"premier", "renowned", "top"} & set(re.findall(r"[a-z]+", text)))


if __name__ == "__main__":
    unittest.main()
