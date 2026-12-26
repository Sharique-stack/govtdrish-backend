from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase

from .loader import Conflict, load_college_data
from .models import College, CollegeSource, Course, Cutoff, Ranking, Stream
from .testing import make_college, make_course, valid_dataset, write_dataset


class LoaderTests(TestCase):
    def load(self, dataset, **kwargs):
        with TemporaryDirectory() as tmp:
            return load_college_data(write_dataset(Path(tmp), dataset), **kwargs)

    def errors_mention(self, dataset, text):
        return any(text in error.message for error in self.load(dataset).errors)

    def test_creates_every_kind_of_record(self):
        report = self.load(valid_dataset())
        self.assertEqual(report.errors, [])
        self.assertEqual(dict(report.created), {"college": 1, "source": 2, "ranking": 1, "course": 1, "cutoff": 1})
        college = College.objects.get(slug="test-institute")
        self.assertEqual((college.estd_year, college.website), (1990, "https://www.test-institute.ac.in"))
        self.assertEqual(list(college.streams.values_list("name", flat=True)), ["Engineering"])
        course = college.courses.get()
        self.assertEqual((course.fee_amount, course.fee_period, course.fee_academic_year), (228000, "per year", "2026-27"))

    def test_second_run_changes_nothing(self):
        self.load(valid_dataset())
        report = self.load(valid_dataset())
        self.assertEqual((sum(report.created.values()), sum(report.filled.values()), report.conflicts), (0, 0, []))

    def test_fills_empty_fields_and_reports_instead_of_overwriting(self):
        make_college(estd_year=None, website="https://edited.test-institute.ac.in")
        report = self.load(valid_dataset())
        college = College.objects.get(slug="test-institute")
        self.assertEqual((college.estd_year, college.website), (1990, "https://edited.test-institute.ac.in"))
        self.assertIn(Conflict("college:test-institute", "website",
                               "https://edited.test-institute.ac.in", "https://www.test-institute.ac.in"), report.conflicts)

    def test_streams_are_add_only(self):
        make_college().streams.add(Stream.objects.get(name="Science"))
        self.load(valid_dataset())
        self.assertEqual(set(College.objects.get(slug="test-institute").streams.values_list("name", flat=True)),
                         {"Science", "Engineering"})

    def test_uncovered_field_is_rejected_and_nothing_loads(self):
        dataset = valid_dataset(); dataset["sources.csv"][0]["covers"] = "name|city|state"
        self.assertTrue(self.errors_mention(dataset, "estd_year"))
        self.assertEqual(College.objects.count(), 0)

    def test_bad_values_are_rejected(self):
        cases = [("colleges.csv", "estd_year", "1700", "estd_year"),
                 ("colleges.csv", "ownership_type", "Public", "ownership_type"),
                 ("colleges.csv", "description", "A premier institute.", "description"),
                 ("sources.csv", "url", "https://www.shiksha.com/college/x", "aggregator"),
                 ("rankings.csv", "rank", "0", "rank"),
                 ("rankings.csv", "rank", "101", "rank"),
                 ("cutoffs.csv", "opening_rank", "9000", "opening_rank"),
                 ("courses.csv", "fee_period", "", "fee_period"),
                 ("courses.csv", "fee_academic_year", "2026-28", "fee_academic_year")]
        for file, column, value, expected in cases:
            with self.subTest(file=file, column=column, value=value):
                dataset = valid_dataset(); dataset[file][0][column] = value
                self.assertTrue(self.errors_mention(dataset, expected))

    def test_cutoff_for_unknown_course_is_rejected(self):
        dataset = valid_dataset(); dataset["cutoffs.csv"][0]["course_name"] = "Not A Course"
        self.assertTrue(self.errors_mention(dataset, "course"))

    def test_dry_run_reports_but_writes_nothing(self):
        self.assertEqual(self.load(valid_dataset(), dry_run=True).created["college"], 1)
        self.assertEqual(College.objects.count(), 0)

    def test_command_raises_when_files_have_errors(self):
        dataset = valid_dataset(); dataset["colleges.csv"][0]["ownership_type"] = "Public"
        with TemporaryDirectory() as tmp, self.assertRaises(CommandError):
            call_command("load_college_data", "--data-dir", str(write_dataset(Path(tmp), dataset)),
                         stdout=StringIO(), stderr=StringIO())

    def test_excel_saved_csv_loads_like_a_clean_one(self):                     # Review Focus 1
        dataset = valid_dataset(); dataset["colleges.csv"][0]["streams"] = " Engineering | Science "
        with TemporaryDirectory() as tmp:
            report = load_college_data(write_dataset(Path(tmp), dataset, excel_style=True))
        self.assertEqual(report.errors, [])
        self.assertEqual(set(College.objects.get(slug="test-institute").streams.values_list("name", flat=True)),
                         {"Engineering", "Science"})

    def test_duplicate_keys_in_one_file_are_errors(self):                      # Review Focus 2
        dataset = valid_dataset(); dataset["colleges.csv"].append(dict(dataset["colleges.csv"][0]))
        self.assertTrue(self.errors_mention(dataset, "duplicate"))

    def test_colleges_missing_from_files_are_left_alone(self):                 # Review Focus 3
        make_college(slug="added-in-admin", name="Added In Admin College", website="https://added.ac.in")
        self.load(valid_dataset())
        self.assertEqual(College.objects.get(slug="added-in-admin").website, "https://added.ac.in")

    def test_cutoff_without_course_name_is_rejected(self):
        dataset = valid_dataset(); dataset["cutoffs.csv"][0]["course_name"] = ""
        self.assertTrue(self.errors_mention(dataset, "course_name"))

    def test_ranking_conflict_is_reported_not_overwritten(self):
        self.load(valid_dataset())
        dataset = valid_dataset(); dataset["rankings.csv"][0]["rank"] = "15"
        report = self.load(dataset)
        self.assertEqual(Ranking.objects.get().rank, 12)
        self.assertIn(Conflict("ranking:test-institute:NIRF:Engineering:2025", "rank", "12", "15"), report.conflicts)

    def test_cutoff_conflict_is_reported_not_overwritten(self):
        self.load(valid_dataset())
        dataset = valid_dataset(); dataset["cutoffs.csv"][0]["closing_rank"] = "7600"
        report = self.load(dataset)
        self.assertEqual(Cutoff.objects.get().closing_rank, 7480)
        record = ("cutoff:test-institute:Computer Science and Engineering (4 Years, Bachelor of Technology)"
                  ":JoSAA:2025:6:OS:OPEN:Gender-Neutral")
        self.assertIn(Conflict(record, "closing_rank", "7480", "7600"), report.conflicts)

    def test_source_already_in_database_covers_fields(self):
        self.load(valid_dataset())
        dataset = valid_dataset(); dataset["sources.csv"] = []
        self.assertEqual(self.load(dataset).errors, [])

    COURSE = "Computer Science and Engineering (4 Years, Bachelor of Technology)"

    def test_fee_group_not_filled_when_fee_amount_conflicts(self):
        make_course(make_college(), name=self.COURSE, fee_amount=200000)
        report = self.load(valid_dataset())
        course = Course.objects.get()
        self.assertEqual((course.fee_amount, course.fee_period, course.fee_academic_year,
                          course.fee_source_url, course.fee_checked), (200000, "", "", "", None))
        self.assertIn("fee_amount", [c.field for c in report.conflicts])

    def test_details_group_not_filled_when_seats_conflict(self):
        make_course(make_college(), name=self.COURSE, seats=60)
        dataset = valid_dataset(); dataset["courses.csv"][0]["seats"] = "120"
        report = self.load(dataset)
        course = Course.objects.get()
        self.assertEqual((course.seats, course.source_url), (60, ""))
        self.assertEqual(course.exams_accepted.count(), 0)
        self.assertIn("seats", [c.field for c in report.conflicts])

    def test_conflicted_field_not_added_to_covers(self):
        make_college(estd_year=1991)
        report = self.load(valid_dataset())
        covered = {name for source in CollegeSource.objects.all() for name in source.covers}
        self.assertNotIn("estd_year", covered)
        self.assertIn("estd_year", [c.field for c in report.conflicts])
        self.assertEqual(College.objects.get().description, "")

    def test_course_row_without_source_is_rejected(self):
        dataset = valid_dataset(); dataset["courses.csv"][0]["source_url"] = ""
        self.assertTrue(self.errors_mention(dataset, "source_url"))


class DistrictOnlyCollegeTests(TestCase):
    load = LoaderTests.load
    errors_mention = LoaderTests.errors_mention

    """Colleges from the Ministry list name a district and state, with no city or owner."""

    def directory_dataset(self):
        dataset = valid_dataset()
        dataset["colleges.csv"] = [{
            "slug": "aazad-college", "name": "Aazad College of Education", "district": "Prakasam",
            "state": "Andhra Pradesh", "institution_type": "Affiliated college",
        }]
        dataset["sources.csv"] = [{
            "slug": "aazad-college", "url": "https://data.gov.in/resource/list-all-colleges-2012-2013",
            "title": "List of all colleges 2012-13", "checked": "2026-12-26",
            "covers": "name|district|state|institution_type",
        }]
        dataset["rankings.csv"] = dataset["courses.csv"] = dataset["cutoffs.csv"] = []
        return dataset

    def test_a_district_stands_in_for_city_and_owner(self):
        report = self.load(self.directory_dataset())
        self.assertEqual(report.errors, [])
        college = College.objects.get(slug="aazad-college")
        self.assertEqual((college.city, college.district, college.ownership_type), ("", "Prakasam", ""))

    def test_without_a_district_the_city_is_still_required(self):
        dataset = self.directory_dataset(); dataset["colleges.csv"][0]["district"] = ""
        self.assertTrue(self.errors_mention(dataset, "city"))

    def test_an_owner_is_never_required(self):
        dataset = self.directory_dataset()
        dataset["colleges.csv"][0].update(district="", city="Prakasam town")
        dataset["sources.csv"][0]["covers"] = "name|city|state|institution_type"
        self.assertEqual(self.load(dataset).errors, [])

    def test_a_district_must_be_covered_by_a_source(self):
        dataset = self.directory_dataset(); dataset["sources.csv"][0]["covers"] = "name|state|institution_type"
        self.assertTrue(self.errors_mention(dataset, "district"))

    def test_the_state_is_always_required(self):
        dataset = self.directory_dataset(); dataset["colleges.csv"][0]["state"] = ""
        self.assertTrue(self.errors_mention(dataset, "state"))
