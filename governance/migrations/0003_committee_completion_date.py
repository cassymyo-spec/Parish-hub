from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("governance", "0002_tenure_policy_seed"), ("governance", "0002_tenure_policy_snapshot")]
    operations = [
        migrations.AddField(
            model_name="leadershipcommittee",
            name="completed_on",
            field=models.DateField(blank=True, null=True),
        ),
    ]
