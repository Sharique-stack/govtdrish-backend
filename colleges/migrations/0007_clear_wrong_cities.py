from django.db import migrations

# College -> the wrong city it was loaded with: a cut-off name ("New" for New Delhi), a district or a
# region. Cleared here; load_college_data then fills the right city or district from the data files.
WRONG_CITIES = {
    "chettinad-academy-of-research-and-education": "Kelambakkam, Chengalpattu District",
    "delhi-teachers-university": "New",
    "guru-gobind-singh-indraprastha-vishwavidyalaya": "New",
    "india-international-university-of-legal-education-and-research": "South",
    "indian-agricultural-research-institute": "New",
    "indian-institute-of-heritage": "New",
    "indian-institute-of-mass-communication-iimc": "New",
    "indira-gandhi-national-open-university": "New",
    "indraprastha-institute-of-information-technology": "New",
    "jamia-hamdard": "New",
    "kanchi-mamunivar-govt-institute-for-postgraduate-studies-and-research": "PUDUCHERRY",
    "khangchendzonga-state-university-formerly-sikkim-state-university": "East",
    "kokrajhar-university": "Btr",
    "medhavi-skills-university-sikkim": "East",
    "morarji-desai-national-institute-of-yoga": "New",
    "national-council-of-educational-research-and-training-ncert": "New",
    "national-institute-of-educational-planning-and-administration-niepa": "New",
    "shri-lal-bahadur-shastri-national-sanskrit-university": "New",
    "shri-rukmani-dwarkadhish-university-of-science-and-technology": "South",
    "sikkim-alpine-university-formerly-eiilm-university": "South",
    "sikkim-international-university": "West Sikkim",
    "sikkim-manipal-university": "East",
    "sikkim-professional-university-formerly-vinayaka-missions-sikkim-university": "East",
    "sikkim-skill-university": "South",
    "south-asian-university": "New",
    "sri-venkateshwara-university": "East",
    "teri-school-of-advanced-studies": "New",
    "the-aryavart-international-university": "North",
    "the-dhamma-dipa-international-buddhist-university": "South",
    "thiruvalluvar-university": "Vellore District",
    "trident-university-of-applied-sciences-sikkim": "West",
}


def clear_wrong_cities(apps, schema_editor):
    College = apps.get_model("colleges", "College")
    CollegeSource = apps.get_model("colleges", "CollegeSource")
    for slug, city in WRONG_CITIES.items():
        college = College.objects.filter(slug=slug, city=city).first()
        if college is None:  # not loaded, or already corrected by an editor
            continue
        if f" in {city}" in college.description:
            college.description = ""
        college.city = ""
        college.save(update_fields=["city", "description"])
        for source in CollegeSource.objects.filter(college=college):
            if "city" in source.covers:
                source.covers = [name for name in source.covers if name != "city"]
                source.save(update_fields=["covers"])


class Migration(migrations.Migration):
    dependencies = [("colleges", "0006_college_district")]
    operations = [migrations.RunPython(clear_wrong_cities, migrations.RunPython.noop)]
