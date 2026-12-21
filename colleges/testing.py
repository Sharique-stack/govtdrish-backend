"""Small factories shared by the colleges tests."""
from .models import College, Course, Cutoff, Exam, Ranking


def make_college(slug="test-institute", **fields):
    defaults = {
        "name": "Test Institute of Technology",
        "city": "Patna",
        "state": "Bihar",
        "ownership_type": "Government",
    }
    defaults.update(fields)
    return College.objects.create(slug=slug, **defaults)


def make_ranking(college, *, list_name="Engineering", year=2025, rank=12):
    return Ranking.objects.create(
        college=college, framework="NIRF", list_name=list_name, year=year, rank=rank,
        source_url="https://www.nirfindia.org/Rankings/2025/EngineeringRanking.html",
    )


def make_course(college, *, name="Computer Science and Engineering (4 Years, Bachelor of Technology)", **fields):
    return Course.objects.create(college=college, name=name, **fields)


def make_cutoff(college, course, **fields):
    defaults = {
        "counselling": "JoSAA",
        "exam": Exam.objects.get(short_name="JEE Main"),
        "year": 2025,
        "round": 6,
        "quota": "OS",
        "seat_type": "OPEN",
        "gender_pool": "Gender-Neutral",
        "opening_rank": 5012,
        "closing_rank": 7480,
        "preparatory": False,
        "source_url": "https://josaa.admissions.nic.in/applicant/seatmatrix/openingclosingrankarchieve.aspx",
    }
    defaults.update(fields)
    return Cutoff.objects.create(college=college, course=course, **defaults)
