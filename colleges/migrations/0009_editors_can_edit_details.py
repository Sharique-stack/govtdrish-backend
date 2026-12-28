from django.contrib.auth.management import create_permissions
from django.db import migrations

NEW_CODENAMES = [f"{action}_{model}" for model in ("collegephoto", "placement", "collegefact")
                 for action in ("view", "add", "change")]


def allow_editors(apps, schema_editor):
    # The permissions of new tables do not exist yet at migration time.
    app_config = apps.get_app_config("colleges")
    app_config.models_module = True
    create_permissions(app_config, apps=apps, verbosity=0)
    app_config.models_module = None
    Group = apps.get_model("auth", "Group")
    Permission = apps.get_model("auth", "Permission")
    group, _ = Group.objects.get_or_create(name="College editors")
    group.permissions.add(*Permission.objects.filter(
        content_type__app_label="colleges", codename__in=NEW_CODENAMES))


class Migration(migrations.Migration):
    dependencies = [("colleges", "0008_college_details")]
    operations = [migrations.RunPython(allow_editors, migrations.RunPython.noop)]
