from django.db import IntegrityError, transaction
from django.test import TestCase

from .models import College, Exam, Stream
from .testing import make_college, make_course, make_ranking


class SchemaTests(TestCase):
    def test_streams_seeded(self):
        self.assertEqual(set(Stream.objects.values_list("name", flat=True)), {
            "Engineering", "Management", "Medical", "Pharmacy", "Law",
            "Science", "Commerce", "Arts", "IT", "Hotel Management"})

    def test_exams_seeded(self):
        self.assertEqual(set(Exam.objects.values_list("short_name", flat=True)), {
            "JEE Main", "JEE Advanced", "NEET-UG", "CUET-UG", "CAT", "XAT", "CMAT", "CLAT", "AILET", "BCECE"})

    def test_estd_year_can_be_unknown(self):
        self.assertIsNone(make_college(estd_year=None).estd_year)

    def test_slug_allows_120_characters(self):
        self.assertEqual(len(make_college(slug="a" * 120).slug), 120)

    def test_ranking_unique_per_framework_list_year(self):
        college = make_college()
        make_ranking(college, rank=12)
        with self.assertRaises(IntegrityError), transaction.atomic():
            make_ranking(college, rank=13)

    def test_course_name_unique_per_college(self):
        college = make_college()
        make_course(college, name="B.Tech CSE")
        with self.assertRaises(IntegrityError), transaction.atomic():
            make_course(college, name="B.Tech CSE")

    def test_primary_ranking_latest_year_then_best_rank_then_list_order(self):
        college = make_college()
        make_ranking(college, list_name="Engineering", year=2024, rank=5)
        make_ranking(college, list_name="University", year=2025, rank=9)
        make_ranking(college, list_name="Engineering", year=2025, rank=9)
        make_ranking(college, list_name="Management", year=2025, rank=12)
        primary = College.objects.prefetch_related("rankings").get(pk=college.pk).primary_nirf_ranking()
        self.assertEqual((primary.list_name, primary.year, primary.rank), ("Engineering", 2025, 9))

    def test_primary_ranking_none_when_unranked(self):
        self.assertIsNone(make_college().primary_nirf_ranking())
