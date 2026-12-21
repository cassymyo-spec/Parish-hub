import uuid
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def link(apps, schema_editor):
    Diocese, Parish = apps.get_model("core", "Diocese"), apps.get_model("core", "Parish")
    for parish in Parish.objects.exclude(diocese_name=""):
        parish.diocese = Diocese.objects.get_or_create(name=parish.diocese_name.strip())[0]
        parish.save(update_fields=["diocese"])


class Migration(migrations.Migration):
    dependencies = [("core", "0002_email_settings"), migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [
        migrations.CreateModel("Diocese", [
            ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
            ("created_at", models.DateTimeField(auto_now_add=True)),
            ("updated_at", models.DateTimeField(auto_now=True)),
            ("name", models.CharField(max_length=120, unique=True)),
            ("overseers", models.ManyToManyField(blank=True, related_name="dioceses", to=settings.AUTH_USER_MODEL)),
        ], options={"ordering": ["name"]}),
        migrations.RenameField("parish", "diocese", "diocese_name"),
        migrations.AddField("parish", "diocese", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="parishes", to="core.diocese")),
        migrations.RunPython(link, migrations.RunPython.noop),
        migrations.RemoveField("parish", "diocese_name"),
    ]
