from importlib import import_module

from django.apps import apps as django_apps
from django.test import TestCase

from colleges.models import College, Course
from colleges.testing import make_college, make_course

migration = import_module("colleges.migrations.0005_clean_seed_data")


class StateNameTests(TestCase):
    def test_spelling_variants_are_unified(self):
        make_college(slug="a", state="Chattisgarh")
        make_college(slug="b", state="Jammu And Kashmir")
        make_college(slug="c", state="Andaman And Nicobar Islands")
        make_college(slug="d", state="Bihar")
        migration.normalise_states(django_apps, None)
        states = dict(College.objects.values_list("slug", "state"))
        self.assertEqual(states, {"a": "Chhattisgarh", "b": "Jammu and Kashmir", "c": "Andaman and Nicobar Islands", "d": "Bihar"})


class DummyCollegeTests(TestCase):
    def test_the_seeded_dummy_and_its_course_are_removed(self):
        dummy = make_college(slug="national-law-school", name="National Law School", estd_year=2000)
        make_course(dummy, name="Dummy course")
        migration.remove_dummy_college(django_apps, None)
        self.assertFalse(College.objects.filter(slug="national-law-school").exists())
        self.assertEqual(Course.objects.count(), 0)

    def test_a_real_record_with_the_same_slug_is_kept(self):
        make_college(slug="national-law-school", name="National Law School", estd_year=1987)
        migration.remove_dummy_college(django_apps, None)
        self.assertTrue(College.objects.filter(slug="national-law-school").exists())
