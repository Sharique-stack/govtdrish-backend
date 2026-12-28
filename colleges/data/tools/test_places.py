import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from places import canonical_state, city_from_address, confirmed_city, district_from_address, find_pin, pin_district  # noqa: E402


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

    def test_new_delhi_keeps_both_words(self):
        self.assertEqual(city_from_address("Hamdard Nagar, New Delhi ", "Delhi"), "New Delhi")
        self.assertEqual(city_from_address("Maidan Garhi,New Delhi, Delhi", "Delhi"), "New Delhi")

    def test_a_district_named_after_the_state_is_not_a_town(self):
        for address, state in (("Damthang, Namchi, South Sikkim", "Sikkim"), ("Tadong, GangtokEast Sikkim", "Sikkim"),
                               ("SingtamDist.- East Sikkim", "Sikkim"), ("Airport Road, South Goa ", "Goa")):
            self.assertEqual(city_from_address(address, state), "")
        self.assertEqual(district_from_address("Damthang, Namchi, South Sikkim,", "Sikkim"), "South Sikkim")
        self.assertEqual(district_from_address("Tadong, GangtokEast Sikkim", "Sikkim"), "East Sikkim")
        self.assertEqual(district_from_address("Dentam, District West Sikkim (Gyalshing)", "Sikkim"), "West Sikkim")
        self.assertEqual(district_from_address("Kaluk, West SikkimSikkim-737121", "Sikkim"), "West Sikkim")
        self.assertEqual(district_from_address("Tadong, Gangtok, Sikkim", "Sikkim"), "")
        self.assertEqual(district_from_address("Janpath, New Delhi", "Delhi"), "")

    def test_a_region_or_a_glued_district_gives_the_town(self):
        self.assertEqual(city_from_address("Kokrajhar, BTR, ", "Assam"), "Kokrajhar")
        self.assertEqual(city_from_address("Serkkadu, VelloreVellore DistrictTamil Nadu", "Tamil Nadu"), "Vellore")

    def test_a_state_name_or_a_locality_is_not_a_town(self):
        self.assertEqual(city_from_address("X, ChhattisgarhChhattisgarh", "Chhattisgarh"), "")
        self.assertEqual(city_from_address("X, Hiran Magri Extension", "Rajasthan"), "")

    def test_empty_or_state_only_addresses_give_nothing(self):
        self.assertEqual(city_from_address("", "Bihar"), "")
        self.assertEqual(city_from_address("Bihar", "Bihar"), "")


POSTAL = {
    "781022": [{"Name": "Beltola", "District": "Kamrup Metropolitan", "Division": "Guwahati", "Region": "Assam"}],
    "221002": [{"Name": "Varanasi City", "District": "Varanasi", "Division": "Varanasi", "Region": "Lucknow HQ"}],
    "562110": [{"Name": "Devanahalli", "District": "Bangalore Rural", "Division": "Bangalore East", "Region": "Bangalore HQ"}],
}


class FindPinTests(unittest.TestCase):
    def test_pins_are_found_in_text(self):
        self.assertEqual(find_pin("Road, Guwahati, Assam-781022"), "781022")
        self.assertEqual(find_pin("Varanasi-221 002 (U.P)"), "221002")
        self.assertEqual(find_pin("no pin here 12345"), "")
        self.assertEqual(find_pin("Pin : 6706456"), "")  # seven digits is not a pin


class ConfirmedCityTests(unittest.TestCase):
    def test_a_town_in_the_address_that_the_pin_confirms(self):
        self.assertEqual(confirmed_city("No. 242, Pir Ajan Fakir Road, Beltola, Guwahati, Assam-781022", "781022", POSTAL), "Guwahati")
        self.assertEqual(confirmed_city("Varanasi-221 002 (U.P)", "221002", POSTAL), "Varanasi")

    def test_a_locality_or_unconfirmed_town_gives_nothing(self):
        self.assertEqual(confirmed_city("Road, Beltola, Assam-781022", "781022", POSTAL), "")
        self.assertEqual(confirmed_city("Devanahalli Town, Bangalore Rural-562110 (Karnataka) Bangalore", "562110", POSTAL), "Bangalore")

    def test_digits_stuck_to_the_town_are_dropped(self):
        self.assertEqual(confirmed_city("Main Road, Varanasi221002", "221002", POSTAL), "Varanasi")

    def test_an_unknown_pin_gives_nothing(self):
        self.assertEqual(confirmed_city("Guwahati 999999", "999999", POSTAL), "")
        self.assertEqual(confirmed_city("Guwahati", "", POSTAL), "")


class PinDistrictTests(unittest.TestCase):
    def test_a_pin_in_one_district_gives_it(self):
        postal = {"781022": [{"District": "Kamrup Metropolitan"}, {"District": "Kamrup Metropolitan"}]}
        self.assertEqual(pin_district("781022", postal), "Kamrup Metropolitan")

    def test_a_pin_spanning_districts_or_unknown_gives_nothing(self):
        postal = {"111111": [{"District": "A"}, {"District": "B"}]}
        self.assertEqual(pin_district("111111", postal), "")
        self.assertEqual(pin_district("222222", postal), "")
        self.assertEqual(pin_district("", postal), "")


if __name__ == "__main__":
    unittest.main()
