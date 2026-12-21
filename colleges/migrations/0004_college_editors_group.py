from django.contrib.auth.management import create_permissions
from django.db import migrations

EDITOR_CODENAMES = [
    "view_college", "add_college", "change_college",
    "view_collegesource", "add_collegesource", "change_collegesource",
    "view_course", "add_course", "change_course",
    "view_ranking", "add_ranking", "change_ranking",
    "view_cutoff", "add_cutoff", "change_cutoff",
    "view_stream", "add_stream", "change_stream",
    "view_exam", "add_exam", "change_exam",
]


def create_group(apps, schema_editor):
    # In a fresh database the permissions do not exist yet at migration time.
    for app_config in apps.get_app_configs():
        app_config.models_module = True
        create_permissions(app_config, apps=apps, verbosity=0)
        app_config.models_module = None
    Group = apps.get_model("auth", "Group")
    Permission = apps.get_model("auth", "Permission")
    group, _ = Group.objects.get_or_create(name="College editors")
    group.permissions.set(Permission.objects.filter(
        content_type__app_label="colleges", codename__in=EDITOR_CODENAMES))


class Migration(migrations.Migration):
    dependencies = [
        ("colleges", "0003_seed_streams_exams"),
        ("auth", "0012_alter_user_first_name_max_length"),
    ]

    operations = [migrations.RunPython(create_group, migrations.RunPython.noop)]
