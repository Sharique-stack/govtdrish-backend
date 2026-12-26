import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from nmc import town  # noqa: E402


class TownTests(unittest.TestCase):
    def test_name_and_address_agree_over_a_locality_in_the_city_field(self):
        self.assertEqual(town("Balaga", "(RIMS), Balaga, Srikakulam-532001 Balaga",
                              "Institute of Medical Sciences, Srikakulam", "Andhra Pradesh"), "Srikakulam")

    def test_appended_city_field_alone_is_not_evidence(self):
        self.assertEqual(town("Muzaffarnagar", "Uma Nagar, Muzaffarpur- 842004 Muzaffarnagar",
                              "Shri Krishna Medical College, Muzzafarpur", "Bihar"), "")

    def test_street_name_is_not_a_town(self):
        self.assertEqual(town("Ashok Rajpath", "Ashok Rajpath Patna Ashok Rajpath",
                              "Ashok Rajpath College", "Bihar"), "")

    def test_town_in_a_road_name_is_not_the_town(self):
        self.assertEqual(town("Jhansi", "Jhansi Road, Lalitpur Jhansi",
                              "Medical College Lalitpur", "Uttar Pradesh"), "")


if __name__ == "__main__":
    unittest.main()
