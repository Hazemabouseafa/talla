from django.db import migrations


def clear_inactive_selections(apps, schema_editor):
    # Formerly hidden selections must not become public just because of the upgrade.
    apps.get_model("core", "Profile").objects.filter(
        featured=True, showcase_ok=False
    ).update(featured=False)


class Migration(migrations.Migration):
    dependencies = [("core", "0009_creator_tools")]
    operations = [
        migrations.RunPython(clear_inactive_selections, migrations.RunPython.noop),
    ]
