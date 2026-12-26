from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext

from colleges.models import Stream
from colleges.pagination import CollegePagination
from colleges.testing import make_college, make_ranking


def stream(college, name):
    college.streams.add(Stream.objects.get(name=name))


class PaginationTests(TestCase):
    def setUp(self):
        for n in range(5):
            make_college(slug=f"college-{n}", name=f"College {n}", city="Patna", state="Bihar")

    def test_no_page_parameters_still_returns_the_plain_list(self):
        body = self.client.get("/api/colleges/").json()
        self.assertIsInstance(body, list)
        self.assertEqual(len(body), 5)

    def test_page_size_returns_a_page_with_links_and_a_total(self):
        body = self.client.get("/api/colleges/?page_size=2").json()
        self.assertEqual(body["count"], 5)
        self.assertEqual(len(body["results"]), 2)
        self.assertIsNone(body["previous"])
        self.assertIn("page=2", body["next"])

    def test_later_pages_continue_the_same_order(self):
        names = lambda page: [c["name"] for c in self.client.get(f"/api/colleges/?page={page}&page_size=2").json()["results"]]
        self.assertEqual(names(1) + names(2) + names(3), [f"College {n}" for n in range(5)])
        last = self.client.get("/api/colleges/?page=3&page_size=2").json()
        self.assertIsNone(last["next"])
        self.assertIn("page=2", last["previous"])

    def test_a_page_past_the_end_is_a_404(self):
        self.assertEqual(self.client.get("/api/colleges/?page=99&page_size=2").status_code, 404)

    def test_page_size_is_capped_and_bad_values_fall_back(self):
        self.assertEqual(CollegePagination.max_page_size, 100)
        body = self.client.get("/api/colleges/?page_size=abc&page=1").json()
        self.assertEqual(body["count"], 5)
        self.assertEqual(len(body["results"]), 5)  # the default page size is larger than 5

    def test_the_default_page_size_is_24(self):
        self.assertEqual(CollegePagination.page_size, 24)

    def test_a_page_costs_a_fixed_number_of_queries(self):
        with CaptureQueriesContext(connection) as queries:
            self.client.get("/api/colleges/?page_size=2")
        self.assertLessEqual(len(queries), 7)


class FilterTests(TestCase):
    def setUp(self):
        a = make_college(slug="iit-test", name="Test Institute of Technology", city="Patna", state="Bihar", ownership_type="Government")
        b = make_college(slug="chennai-eng", name="Chennai Engineering College", city="Chennai", state="Tamil Nadu", ownership_type="Private")
        c = make_college(slug="patna-med", name="Patna Medical College", city="Patna", state="Bihar", ownership_type="Government")
        stream(a, "Engineering"); stream(b, "Engineering"); stream(c, "Medical")
        make_ranking(a, rank=3)

    def slugs(self, query):
        body = self.client.get(f"/api/colleges/?{query}").json()
        items = body["results"] if isinstance(body, dict) else body
        return [c["slug"] for c in items]

    def test_stream_filter(self):
        self.assertEqual(self.slugs("stream=Medical"), ["patna-med"])
        self.assertEqual(self.slugs("stream=engineering"), ["iit-test", "chennai-eng"])

    def test_an_unknown_stream_matches_nothing(self):
        self.assertEqual(self.slugs("stream=Nonsense"), [])

    def test_state_and_ownership_filters_ignore_case(self):
        self.assertEqual(self.slugs("state=bihar"), ["iit-test", "patna-med"])
        self.assertEqual(self.slugs("ownership=private"), ["chennai-eng"])

    def test_text_search_matches_name_city_state_and_slug(self):
        self.assertEqual(self.slugs("q=patna"), ["iit-test", "patna-med"])
        self.assertEqual(self.slugs("q=TAMIL"), ["chennai-eng"])
        self.assertEqual(self.slugs("q=chennai-eng"), ["chennai-eng"])

    def test_filters_combine_and_work_with_pages(self):
        body = self.client.get("/api/colleges/?state=Bihar&stream=Engineering&page_size=10").json()
        self.assertEqual([c["slug"] for c in body["results"]], ["iit-test"])
        self.assertEqual(body["count"], 1)

    def test_hostile_text_is_just_text(self):
        self.assertEqual(self.slugs("q=%3Cscript%3E"), [])
        self.assertEqual(self.slugs("q=%25"), [])

    def test_ranked_colleges_come_first(self):
        self.assertEqual(self.slugs("stream=Engineering"), ["iit-test", "chennai-eng"])


class FacetTests(TestCase):
    def test_facets_count_states_streams_and_ownerships(self):
        a = make_college(slug="a", name="A", state="Bihar", ownership_type="Government")
        b = make_college(slug="b", name="B", state="Bihar", ownership_type="Private")
        c = make_college(slug="c", name="C", state="Assam", ownership_type="Government")
        stream(a, "Engineering"); stream(b, "Engineering"); stream(c, "Medical")
        body = self.client.get("/api/colleges/facets/").json()
        self.assertEqual(body["states"], [{"name": "Assam", "count": 1}, {"name": "Bihar", "count": 2}])
        self.assertEqual(body["ownerships"], [{"name": "Government", "count": 2}, {"name": "Private", "count": 1}])
        streams = {s["name"]: s["count"] for s in body["streams"]}
        self.assertEqual(streams["Engineering"], 2)
        self.assertEqual(streams["Medical"], 1)
        self.assertEqual(streams["Law"], 0)  # every stream is listed, empty ones with 0

    def test_facets_do_not_clash_with_a_college_page(self):
        make_college(slug="a", name="A")
        self.assertEqual(self.client.get("/api/colleges/a/").status_code, 200)
