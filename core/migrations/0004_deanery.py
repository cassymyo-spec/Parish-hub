import uuid

import django.db.models.deletion
from django.db import migrations, models


def assign_existing_parishes(apps, schema_editor):
    Diocese = apps.get_model("core", "Diocese")
    Deanery = apps.get_model("core", "Deanery")
    Parish = apps.get_model("core", "Parish")
    alias = schema_editor.connection.alias

    unassigned_diocese = None
    for parish in Parish.objects.using(alias).all().iterator():
        if parish.diocese_id:
            diocese_id = parish.diocese_id
        else:
            if unassigned_diocese is None:
                unassigned_diocese, _ = Diocese.objects.using(alias).get_or_create(
                    name="Unassigned Diocese"
                )
            diocese_id = unassigned_diocese.pk
        deanery, _ = Deanery.objects.using(alias).get_or_create(
            diocese_id=diocese_id,
            name="Unassigned Deanery",
        )
        parish.deanery_id = deanery.pk
        # Keep the legacy diocese relationship consistent with the new parent.
        parish.diocese_id = diocese_id
        parish.save(using=alias, update_fields=["deanery", "diocese"])


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0003_diocese"),
    ]

    operations = [
        migrations.CreateModel(
            name="Deanery",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("name", models.CharField(max_length=120)),
                ("is_active", models.BooleanField(default=True)),
                ("diocese", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="deaneries", to="core.diocese")),
            ],
            options={"ordering": ["diocese__name", "name"]},
        ),
        migrations.AddField(
            model_name="parish",
            name="deanery",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="parishes", to="core.deanery"),
        ),
        migrations.RunPython(assign_existing_parishes, migrations.RunPython.noop),
        migrations.AddConstraint(
            model_name="deanery",
            constraint=models.UniqueConstraint(fields=("diocese", "name"), name="unique_deanery_name_per_diocese"),
        ),
    ]
