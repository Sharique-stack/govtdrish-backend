import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from places import streams_from_name  # noqa: E402


class StreamsFromNameTests(unittest.TestCase):
    def test_only_what_the_name_says(self):
        self.assertEqual(streams_from_name("National Law University"), ["Law"])
        self.assertEqual(streams_from_name("Bihar University of Health Sciences"), ["Medical"])
        self.assertEqual(streams_from_name("Gujarat Technological University"), ["Engineering"])
        self.assertEqual(streams_from_name("Maharashtra University of Pharmacy"), ["Pharmacy"])
        self.assertEqual(streams_from_name("Institute of Hotel Management University"), ["Management", "Hotel Management"])

    def test_several_words_give_several_streams(self):
        self.assertEqual(streams_from_name("Xyz University of Science and Technology"), ["Engineering", "Science"])
        self.assertEqual(streams_from_name("Abc University of Management and Information Technology"),
                         ["Engineering", "Management", "IT"])

    def test_a_general_name_gives_nothing(self):
        self.assertEqual(streams_from_name("Magadh University"), [])
        self.assertEqual(streams_from_name("Sri Sai University"), [])

    def test_former_names_and_brackets_do_not_count(self):
        self.assertEqual(streams_from_name("Dev University (formerly Dev Law College)"), [])
        self.assertEqual(streams_from_name("Dev University formerly Dev Technical University"), [])

    def test_words_must_match_whole(self):
        self.assertEqual(streams_from_name("Lawrence University"), [])
        self.assertEqual(streams_from_name("Artsakh University"), [])


if __name__ == "__main__":
    unittest.main()
