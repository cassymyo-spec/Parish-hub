from django.db import migrations, models


def seed_default_policy(apps, schema_editor):
    Settings = apps.get_model("governance", "GovernanceSettings")
    Settings.objects.get_or_create(pk=1, defaults={"tenure_years": 4})


def remove_seed_policy(apps, schema_editor):
    Settings = apps.get_model("governance", "GovernanceSettings")
    Settings.objects.filter(pk=1).delete()


class Migration(migrations.Migration):
    dependencies = [("governance", "0001_initial")]
    operations = [
        migrations.AlterField(
            model_name="leadershipcommittee",
            name="tenure_years",
            field=models.PositiveSmallIntegerField(blank=True, default=None, null=True),
        ),
        migrations.RunPython(seed_default_policy, remove_seed_policy),
    ]
