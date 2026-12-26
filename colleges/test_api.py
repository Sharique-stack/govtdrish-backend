from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext

from .testing import make_college, make_course, make_cutoff, make_ranking


class ApiTests(TestCase):
    def test_list_keeps_old_fields_and_adds_new_ones(self):
        make_ranking(make_college(), rank=3)
        item = self.client.get("/api/colleges/").json()["results"][0]
        self.assertLessEqual({"id", "name", "slug", "city", "state", "ownership_type", "nirf_rank", "institution_type",
                              "estd_year", "streams", "nirf_list", "nirf_year", "has_cutoffs"}, set(item))
        self.assertEqual((item["nirf_rank"], item["nirf_list"], item["nirf_year"]), (3, "Engineering", 2025))

    def test_unranked_college_gets_nulls_not_placeholders(self):
        make_college(estd_year=None)
        item = self.client.get("/api/colleges/").json()["results"][0]
        self.assertEqual((item["nirf_rank"], item["nirf_list"], item["estd_year"], item["has_cutoffs"]), (None, None, None, False))

    def test_detail_has_null_cutoff_rank_and_no_embedded_cutoffs(self):
        college = make_college(); make_cutoff(college, make_course(college))
        body = self.client.get("/api/colleges/test-institute/").json()
        self.assertIsNone(body["cutoff_rank"]); self.assertTrue(body["has_cutoffs"]); self.assertNotIn("cutoffs", body)

    def test_total_fees_only_for_whole_programme_fees(self):
        college = make_college()
        make_course(college, name="Per year", fee_amount=228000, fee_period="per year", fee_academic_year="2026-27")
        make_course(college, name="Whole", fee_amount=900000, fee_period="whole programme", fee_academic_year="2026-27")
        courses = {c["name"]: c for c in self.client.get("/api/colleges/test-institute/").json()["courses"]}
        self.assertEqual((courses["Per year"]["total_fees"], courses["Per year"]["fee_amount"]), (None, 228000))
        self.assertEqual(courses["Whole"]["total_fees"], 900000)

    def test_cutoffs_endpoint_filters(self):
        college = make_college(); course = make_course(college)
        make_cutoff(college, course, seat_type="OPEN", closing_rank=7480)
        make_cutoff(college, course, seat_type="SC", opening_rank=20000, closing_rank=31000)
        rows = self.client.get("/api/colleges/test-institute/cutoffs/?seat_type=OPEN").json()
        self.assertEqual([(r["seat_type"], r["closing_rank"]) for r in rows], [("OPEN", 7480)])

    def test_cutoffs_endpoint_rejects_unknown_values(self):
        make_college()
        self.assertEqual(self.client.get("/api/colleges/test-institute/cutoffs/?quota=XX").status_code, 400)

    def test_list_orders_by_best_rank_with_unranked_last(self):
        make_ranking(make_college(slug="a-college", name="A College"), rank=5)
        make_college(slug="b-college", name="B College")
        make_ranking(make_college(slug="c-college", name="C College"), rank=1)
        self.assertEqual([i["slug"] for i in self.client.get("/api/colleges/").json()["results"]], ["c-college", "a-college", "b-college"])

    def test_list_query_count_does_not_grow_per_college(self):
        for n in range(5):
            make_ranking(make_college(slug=f"college-{n}", name=f"College {n}"), rank=n + 1)
        with CaptureQueriesContext(connection) as queries:
            self.client.get("/api/colleges/")
        self.assertLessEqual(len(queries), 6)

    def test_voice_counselor_names_best_ranked_college_in_state(self):
        make_ranking(make_college(slug="weaker", name="Weaker College"), rank=20)
        make_ranking(make_college(slug="stronger", name="Stronger College"), rank=7)
        body = self.client.post("/api/voice-counselor/", {"text": "best college in bihar"},
                                content_type="application/json").json()
        self.assertIn("Stronger College", body["reply"]); self.assertEqual(body["data"][0]["rank"], 7)
