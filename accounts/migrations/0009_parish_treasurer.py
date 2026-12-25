from django.db import migrations


def rename(old, new):
    def run(apps, schema_editor):
        Role = apps.get_model("accounts", "Role")
        if not Role.objects.filter(parish=None, name=new).exists():
            Role.objects.filter(parish=None, name=old).update(name=new)

    return run


class Migration(migrations.Migration):
    dependencies = [("accounts", "0008_organization_membership")]
    operations = [migrations.RunPython(rename("Treasurer", "Parish Treasurer"), rename("Parish Treasurer", "Treasurer"))]
