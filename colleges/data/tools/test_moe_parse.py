import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from moe_parse import parse_record  # noqa: E402

RECORD = {
    "s_no_": "1", "university_name": "Acharya Nagarjuna University, Guntur (Id: U-0003)",
    "college_name": "Aazad College of Education (Id: C-39230)", "college_type": "Affiliated College",
    "state_name": "Andhra Pradesh", "district_name": "Prakasam",
}


class ParseRecordTests(unittest.TestCase):
    def test_ids_are_split_off_names(self):
        row = parse_record(RECORD)
        self.assertEqual((row["name"], row["college_id"]), ("Aazad College of Education", 39230))
        self.assertEqual(row["university"], "Acharya Nagarjuna University, Guntur")

    def test_place_and_type(self):
        row = parse_record(RECORD)
        self.assertEqual((row["state"], row["district"], row["institution_type"]), ("Andhra Pradesh", "Prakasam", "Affiliated college"))

    def test_state_names_use_the_site_spelling(self):
        row = parse_record({**RECORD, "state_name": "Andaman & Nicobar Islands"})
        self.assertEqual(row["state"], "Andaman and Nicobar Islands")

    def test_shouting_names_and_districts_are_tidied(self):
        row = parse_record({**RECORD, "college_name": "RASTOGI COLLEGE OF NURSING, VILL-TEDESARA (Id: C-32998)", "district_name": "RAJNANDGAON"})
        self.assertEqual(row["name"], "Rastogi College of Nursing, Vill-Tedesara")
        self.assertEqual(row["district"], "Rajnandgaon")

    def test_constituent_colleges_have_no_site_type(self):
        self.assertEqual(parse_record({**RECORD, "college_type": "Constituent / University College"})["institution_type"], "")

    def test_centres_are_not_colleges(self):
        for kind in ("Recognized Center", "PG Center / Off-Campus Center"):
            self.assertIsNone(parse_record({**RECORD, "college_type": kind}))

    def test_a_record_without_a_name_or_state_is_skipped(self):
        self.assertIsNone(parse_record({**RECORD, "college_name": " (Id: C-1)"}))
        self.assertIsNone(parse_record({**RECORD, "state_name": ""}))


if __name__ == "__main__":
    unittest.main()
