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


def valid_dataset():
    """One row per data file for the college `test-institute`, all values valid."""
    source_title = "National Institutional Ranking Framework"
    return {
        "colleges.csv": [{
            "slug": "test-institute", "name": "Test Institute of Technology", "city": "Patna",
            "state": "Bihar", "ownership_type": "Government", "institution_type": "IIT",
            "estd_year": "1990", "website": "https://www.test-institute.ac.in",
            "streams": "Engineering", "description": "",
        }],
        "sources.csv": [
            {"slug": "test-institute", "url": "https://www.nirfindia.org/Rankings/2025/EngineeringRanking.html",
             "title": source_title, "checked": "2025-12-01",
             "covers": "name|city|state|ownership_type|institution_type|estd_year|website"},
            {"slug": "test-institute", "url": "https://josaa.admissions.nic.in/",
             "title": "JoSAA", "checked": "2025-12-01", "covers": "streams"},
        ],
        "rankings.csv": [{
            "slug": "test-institute", "framework": "NIRF", "list": "Engineering", "year": "2025",
            "rank": "12", "source_url": "https://www.nirfindia.org/Rankings/2025/EngineeringRanking.html",
        }],
        "courses.csv": [{
            "slug": "test-institute",
            "course_name": "Computer Science and Engineering (4 Years, Bachelor of Technology)",
            "duration_years": "4", "exams": "JEE Main", "fee_amount": "228000",
            "fee_period": "per year", "fee_academic_year": "2026-27",
            "fee_source_url": "https://www.test-institute.ac.in/fees.pdf",
            "source_url": "https://www.test-institute.ac.in/programmes", "checked": "2025-12-01",
        }],
        "cutoffs.csv": [{
            "slug": "test-institute",
            "course_name": "Computer Science and Engineering (4 Years, Bachelor of Technology)",
            "counselling": "JoSAA", "exam": "JEE Main", "year": "2025", "round": "6", "quota": "OS",
            "seat_type": "OPEN", "gender_pool": "Gender-Neutral", "opening_rank": "5012",
            "closing_rank": "7480", "preparatory": "N",
            "source_url": "https://josaa.admissions.nic.in/applicant/seatmatrix/openingclosingrankarchieve.aspx",
        }],
    }


def write_dataset(directory, dataset, *, excel_style=False):
    """Write each file with the COLUMNS header order; missing keys become ''."""
    import csv
    from pathlib import Path

    from .loader import COLUMNS

    directory = Path(directory)
    encoding = "utf-8-sig" if excel_style else "utf-8"
    for filename, rows in dataset.items():
        with open(directory / filename, "w", encoding=encoding, newline="") as handle:
            writer = csv.writer(handle, lineterminator="\r\n" if excel_style else "\n")
            writer.writerow(COLUMNS[filename])
            for row in rows:
                writer.writerow([row.get(column, "") for column in COLUMNS[filename]])
    return directory
