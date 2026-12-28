"""Photos, placements and facts: loading rules, admin rules and the detail API."""
import tempfile
from datetime import date

from django.core.exceptions import ValidationError
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext

from .loader import load_college_data
from .models import CollegeFact, CollegePhoto, Placement
from .testing import make_college, valid_dataset, write_dataset

PHOTO = {
    "slug": "test-institute", "image_url": "https://upload.wikimedia.org/a.jpg",
    "page_url": "https://commons.wikimedia.org/wiki/File:A.jpg", "caption": "Main building", "credit": "A Photographer",
    "licence": "CC BY-SA", "licence_url": "https://creativecommons.org/licenses/by-sa/4.0", "position": "1",
    "checked": "2025-12-01",
}
PLACEMENT = {
    "slug": "test-institute", "list": "Engineering", "programme": "UG (4 years)", "academic_year": "2023-24",
    "graduated": "400", "placed": "310", "higher_studies": "50", "median_salary": "1200000",
    "source_url": "https://www.nirfindia.org/nirfpdfcdn/2025/pdf/Engineering/IR-E-U-0001.pdf", "checked": "2025-12-01",
}
FACT = {
    "slug": "test-institute", "kind": "NAAC grade", "value": "A+", "academic_year": "",
    "source_url": "https://www.naac.gov.in/", "checked": "2025-12-01",
}


class DetailsLoaderTests(TestCase):
    def load(self, **files):
        dataset = valid_dataset()
        dataset.update({f"{name}.csv": rows for name, rows in files.items()})
        with tempfile.TemporaryDirectory() as directory:
            return load_college_data(write_dataset(directory, dataset))

    def assertRefused(self, text, **files):
        report = self.load(**files)
        self.assertTrue(any(text in error.message for error in report.errors), report.errors)
        self.assertEqual((CollegePhoto.objects.count(), Placement.objects.count(), CollegeFact.objects.count()), (0, 0, 0))

    def test_loads_all_three_and_a_second_run_changes_nothing(self):
        report = self.load(photos=[PHOTO], placements=[PLACEMENT], facts=[FACT])
        self.assertEqual(report.errors, [])
        self.assertEqual((report.created["photo"], report.created["placement"], report.created["fact"]), (1, 1, 1))
        again = self.load(photos=[PHOTO], placements=[PLACEMENT], facts=[FACT])
        self.assertEqual((sum(again.created.values()), sum(again.filled.values()), again.conflicts), (0, 0, []))

    def test_the_files_are_optional(self):
        self.assertEqual(self.load().errors, [])

    def test_a_photo_needs_a_credit_and_an_allowed_licence(self):
        self.assertRefused("credit is required", photos=[{**PHOTO, "credit": ""}])
        self.assertRefused("licence is required", photos=[{**PHOTO, "licence": ""}])
        self.assertRefused("licence must be one of", photos=[{**PHOTO, "licence": "Google Images"}])
        self.assertRefused("licence_url is required", photos=[{**PHOTO, "licence_url": ""}])
        self.assertRefused("page_url is required", photos=[{**PHOTO, "page_url": ""}])
        self.assertRefused("https://", photos=[{**PHOTO, "image_url": "http://example.org/a.jpg"}])

    def test_aggregator_sites_are_refused(self):
        self.assertRefused("aggregator", photos=[{**PHOTO, "image_url": "https://images.shiksha.com/a.jpg"}])
        self.assertRefused("aggregator", facts=[{**FACT, "source_url": "https://www.careers360.com/x"}])

    def test_a_placement_needs_a_year_and_a_number(self):
        self.assertRefused("academic_year is required", placements=[{**PLACEMENT, "academic_year": ""}])
        empty = dict.fromkeys(("graduated", "placed", "higher_studies", "median_salary"), "")
        self.assertRefused("at least one number", placements=[{**PLACEMENT, **empty}])

    def test_facts_are_checked_by_kind(self):
        self.assertRefused("NAAC grade must be", facts=[{**FACT, "value": "Excellent"}])
        self.assertRefused("not an email", facts=[{**FACT, "kind": "Email", "value": "call us"}])
        self.assertRefused("required for a hostel fee", facts=[{**FACT, "kind": "Hostel fee", "value": "Rs 40,000 per year"}])
        self.assertRefused("source_url is required", facts=[{**FACT, "source_url": ""}])

    def test_a_different_number_is_reported_and_not_mixed_in(self):
        self.load(placements=[{**PLACEMENT, "median_salary": ""}])
        report = self.load(placements=[{**PLACEMENT, "placed": "999"}])
        self.assertEqual([conflict.field for conflict in report.conflicts], ["placed"])
        saved = Placement.objects.get()
        self.assertEqual((saved.placed, saved.median_salary), (310, None))


class PhotoAdminRuleTests(TestCase):
    def photo(self, **fields):
        return CollegePhoto(college=make_college(), **{**{k: v for k, v in PHOTO.items() if k != "slug"},
                                                       "checked": date(2025, 12, 1), **fields})

    def test_an_editor_cannot_save_an_open_licence_without_its_page(self):
        with self.assertRaises(ValidationError):
            self.photo(page_url="").full_clean()

    def test_our_own_photo_needs_no_page(self):
        self.photo(page_url="", licence="Our own photo", licence_url="").full_clean()


class DetailsApiTests(TestCase):
    def test_detail_lists_photos_in_order_with_placements_and_facts(self):
        college = make_college()
        base = {"college": college, "credit": "A", "licence": "CC0", "checked": date(2025, 12, 1)}
        CollegePhoto.objects.create(image_url="https://e.org/2.jpg", position=2, **base)
        CollegePhoto.objects.create(image_url="https://e.org/1.jpg", position=1, **base)
        Placement.objects.create(college=college, list_name="Law", programme="UG (5 years)", academic_year="2023-24",
                                 placed=0, source_url="https://e.org/p.pdf", checked=date(2025, 12, 1))
        CollegeFact.objects.create(college=college, kind="Hostel", value="For boys and girls",
                                   source_url="https://e.org/h", checked=date(2025, 12, 1))
        body = self.client.get("/api/colleges/test-institute/").json()
        self.assertEqual([p["image_url"][-5:] for p in body["photos"]], ["1.jpg", "2.jpg"])
        self.assertEqual((body["placements"][0]["list"], body["placements"][0]["placed"], body["placements"][0]["median_salary"]), ("Law", 0, None))
        self.assertEqual(body["facts"][0]["kind"], "Hostel")

    def test_a_college_without_details_gets_empty_lists_and_the_list_api_is_unchanged(self):
        make_college()
        body = self.client.get("/api/colleges/test-institute/").json()
        self.assertEqual((body["photos"], body["placements"], body["facts"]), ([], [], []))
        self.assertNotIn("photos", self.client.get("/api/colleges/").json()["results"][0])

    def test_the_detail_query_count_is_bounded(self):
        make_college()
        with CaptureQueriesContext(connection) as queries:
            self.client.get("/api/colleges/test-institute/")
        self.assertLessEqual(len(queries), 14)
