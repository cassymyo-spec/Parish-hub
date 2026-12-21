from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("governance", "0001_initial")]
    operations = [
        migrations.AlterField(
            model_name="leadershipcommittee",
            name="tenure_years",
            field=models.PositiveSmallIntegerField(blank=True, default=None, null=True),
        ),
    ]
