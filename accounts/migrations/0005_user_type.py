from django.db import migrations, models


def set_user_type(apps, schema_editor):
    User = apps.get_model("accounts", "User")
    User.objects.filter(is_clergy=True).update(user_type="clergy")


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0004_activitylog_activity_parish_created_idx_and_more"),
    ]

    operations = [
        migrations.AddField(
            model_name="user",
            name="user_type",
            field=models.CharField(
                choices=[("clergy", "Clergy"), ("parish_council", "Parish Council"), ("staff", "Staff")],
                default="staff",
                max_length=20,
            ),
        ),
        migrations.RunPython(set_user_type, migrations.RunPython.noop),
    ]
