from django.db import migrations


def backfill(apps, schema_editor):
    User = apps.get_model("accounts", "User")
    Membership = apps.get_model("accounts", "ParishMembership")
    Role = apps.get_model("accounts", "Role")
    Parish = apps.get_model("core", "Parish")
    for user in User.objects.filter(is_superuser=False, parish__isnull=False):
        membership, _ = Membership.objects.get_or_create(
            user=user, parish_id=user.parish_id,
            defaults={"role_id": user.role_id, "main_church_access": user.main_church_access},
        )
        membership.outstations.set(user.outstations.filter(parish_id=user.parish_id))
    if Parish.objects.count() == 1:
        Role.objects.filter(is_system=False, parish=None).update(parish=Parish.objects.get())


class Migration(migrations.Migration):
    dependencies = [("accounts", "0006_memberships")]
    operations = [migrations.RunPython(backfill, migrations.RunPython.noop)]
