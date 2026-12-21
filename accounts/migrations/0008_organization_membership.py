import accounts.models
import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0007_backfill_memberships"),
        ("core", "0004_deanery"),
    ]
    operations = [
        migrations.CreateModel(
            name="OrganizationMembership",
            fields=[
                ("id", models.UUIDField(default=__import__("uuid").uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("scope_type", models.CharField(choices=[("diocese", "Diocese"), ("deanery", "Deanery")], max_length=12)),
                ("permissions", models.JSONField(blank=True, default=accounts.models.default_oversight_permissions)),
                ("is_active", models.BooleanField(default=True)),
                ("deanery", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name="memberships", to="core.deanery")),
                ("diocese", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name="memberships", to="core.diocese")),
                ("user", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="organization_memberships", to="accounts.user")),
            ],
            options={"ordering": ["scope_type", "created_at"]},
        ),
        migrations.AddConstraint(
            model_name="organizationmembership",
            constraint=models.CheckConstraint(
                condition=models.Q(models.Q(("scope_type", "diocese"), ("diocese__isnull", False), ("deanery__isnull", True)), models.Q(("scope_type", "deanery"), ("diocese__isnull", True), ("deanery__isnull", False)), _connector="OR"),
                name="org_membership_exactly_one_scope",
            ),
        ),
        migrations.AddConstraint(model_name="organizationmembership", constraint=models.UniqueConstraint(condition=models.Q(("scope_type", "diocese")), fields=("user", "diocese"), name="uniq_user_diocese_membership")),
        migrations.AddConstraint(model_name="organizationmembership", constraint=models.UniqueConstraint(condition=models.Q(("scope_type", "deanery")), fields=("user", "deanery"), name="uniq_user_deanery_membership")),
    ]
