from django.db import migrations

# Spellings that earlier lists used for the same state.
STATE_SPELLINGS = {
    "Chattisgarh": "Chhattisgarh",
    "Jammu And Kashmir": "Jammu and Kashmir",
    "Andaman And Nicobar Islands": "Andaman and Nicobar Islands",
}


def normalise_states(apps, schema_editor):
    College = apps.get_model("colleges", "College")
    for old, new in STATE_SPELLINGS.items():
        College.objects.filter(state=old).update(state=new)


def remove_dummy_college(apps, schema_editor):
    """The placeholder college from the first demo (its courses go with it)."""
    College = apps.get_model("colleges", "College")
    College.objects.filter(slug="national-law-school", name="National Law School", estd_year=2000).delete()


class Migration(migrations.Migration):
    dependencies = [("colleges", "0004_college_editors_group")]
    operations = [
        migrations.RunPython(normalise_states, migrations.RunPython.noop),
        migrations.RunPython(remove_dummy_college, migrations.RunPython.noop),
    ]
