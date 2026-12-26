import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from places import canonical_state, city_from_address  # noqa: E402


class CanonicalStateTests(unittest.TestCase):
    def test_spelling_variants_become_one_name(self):
        for variant in ("Jammu And Kashmir", "Jammu & Kashmir", "jammu and kashmir "):
            self.assertEqual(canonical_state(variant), "Jammu and Kashmir")
        self.assertEqual(canonical_state("Chattisgarh"), "Chhattisgarh")
        self.assertEqual(canonical_state("Andaman And Nicobar Islands"), "Andaman and Nicobar Islands")
        self.assertEqual(canonical_state("Orissa"), "Odisha")

    def test_a_clean_name_is_only_trimmed(self):
        self.assertEqual(canonical_state("Uttar Pradesh "), "Uttar Pradesh")

    def test_an_unknown_name_is_left_alone(self):
        self.assertEqual(canonical_state(" Atlantis "), "Atlantis")


class CityFromAddressTests(unittest.TestCase):
    def test_last_part_is_the_town(self):
        self.assertEqual(city_from_address("Zainul Abidin Road,Aligarh", "Uttar Pradesh"), "Aligarh")
        self.assertEqual(city_from_address("SherGanj, Satna ", "Madhya Pradesh"), "Satna")
        self.assertEqual(
            city_from_address("Mahatma Gandhi Labour Institute (MGLI), Drive-in Road, Memnagar, Ahmedabad", "Gujarat"),
            "Ahmedabad",
        )

    def test_state_pin_and_district_words_are_stripped(self):
        self.assertEqual(
            city_from_address("Village Rampur, Dist. Satna, Madhya Pradesh - 485001", "Madhya Pradesh"), "Satna"
        )
        self.assertEqual(city_from_address("12 Park Street, Kolkata 700016", "West Bengal"), "Kolkata")
        self.assertEqual(city_from_address("Civil Lines, Raipur (C.G.)", "Chhattisgarh"), "Raipur")

    def test_streets_and_sub_districts_are_not_towns(self):
        self.assertEqual(city_from_address("NH-8, Jaipur Road", "Rajasthan"), "")
        self.assertEqual(city_from_address("Sector 5, Tehsil Sanganer", "Rajasthan"), "")

    def test_text_glued_together_without_a_separator_is_split(self):
        self.assertEqual(city_from_address("Plot 1, Ajmer RoadJaipur", "Rajasthan"), "Jaipur")
        self.assertEqual(city_from_address("Main Road, AgartalaTripura", "Tripura"), "Agartala")
        self.assertEqual(city_from_address("Main Road, KotaRAJASTHAN", "Rajasthan"), "Kota")
        self.assertEqual(city_from_address("X, Indore IndoreMadhya Pradesh", "Madhya Pradesh"), "Indore")
        self.assertEqual(city_from_address("X, ChennaiGuindyChennai", "Tamil Nadu"), "Chennai")

    def test_district_markers_are_removed(self):
        self.assertEqual(city_from_address("X, Baridua Dist. Ri-Bhoi", "Meghalaya"), "Ri-Bhoi")
        self.assertEqual(city_from_address("X, Abu RoadDistrict - Sirohi", "Rajasthan"), "Sirohi")
        self.assertEqual(city_from_address("X, Imphal East District", "Manipur"), "Imphal East")

    def test_a_state_name_or_a_locality_is_not_a_town(self):
        self.assertEqual(city_from_address("X, ChhattisgarhChhattisgarh", "Chhattisgarh"), "")
        self.assertEqual(city_from_address("X, Hiran Magri Extension", "Rajasthan"), "")

    def test_empty_or_state_only_addresses_give_nothing(self):
        self.assertEqual(city_from_address("", "Bihar"), "")
        self.assertEqual(city_from_address("Bihar", "Bihar"), "")


if __name__ == "__main__":
    unittest.main()
