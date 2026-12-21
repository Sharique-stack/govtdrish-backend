from django.db import migrations
from django.utils.text import slugify

STREAMS = [
    "Engineering", "Management", "Medical", "Pharmacy", "Law",
    "Science", "Commerce", "Arts", "IT", "Hotel Management",
]

EXAMS = [
    ("Joint Entrance Examination (Main)", "JEE Main", "jee-main"),
    ("Joint Entrance Examination (Advanced)", "JEE Advanced", "jee-advanced"),
    ("National Eligibility cum Entrance Test (UG)", "NEET-UG", "neet-ug"),
    ("Common University Entrance Test (UG)", "CUET-UG", "cuet-ug"),
    ("Common Admission Test", "CAT", "cat"),
    ("Xavier Aptitude Test", "XAT", "xat"),
    ("Common Management Admission Test", "CMAT", "cmat"),
    ("Common Law Admission Test", "CLAT", "clat"),
    ("All India Law Entrance Test", "AILET", "ailet"),
    ("Bihar Combined Entrance Competitive Examination", "BCECE", "bcece"),
]


def seed(apps, schema_editor):
    Stream = apps.get_model("colleges", "Stream")
    Exam = apps.get_model("colleges", "Exam")
    for name in STREAMS:
        Stream.objects.get_or_create(slug=slugify(name), defaults={"name": name})
    for name, short_name, slug in EXAMS:
        Exam.objects.get_or_create(slug=slug, defaults={"name": name, "short_name": short_name})


class Migration(migrations.Migration):

    dependencies = [
        ("colleges", "0002_college_data_schema"),
    ]

    operations = [
        migrations.RunPython(seed, migrations.RunPython.noop),
    ]
