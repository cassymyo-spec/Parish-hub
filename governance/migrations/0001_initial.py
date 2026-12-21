import datetime
import uuid
import django.db.models.deletion
from django.db import migrations, models

class Migration(migrations.Migration):
    initial = True
    dependencies = [("core", "0004_deanery"), ("people", "0001_initial")]
    operations = [
        migrations.CreateModel(name="GovernanceSettings", fields=[("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")), ("tenure_years", models.PositiveSmallIntegerField(default=4)), ("updated_at", models.DateTimeField(auto_now=True))], options={"verbose_name_plural": "governance settings"}),
        migrations.CreateModel(name="LeadershipCommittee", fields=[
            ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)), ("created_at", models.DateTimeField(auto_now_add=True)), ("updated_at", models.DateTimeField(auto_now=True)),
            ("name", models.CharField(default="Leadership Committee", max_length=120)), ("scope_type", models.CharField(choices=[("diocese", "Diocese"), ("deanery", "Deanery"), ("parish", "Parish"), ("outstation", "Outstation")], max_length=12)),
            ("term_start", models.DateField(default=datetime.date.today)), ("term_end", models.DateField(blank=True)), ("tenure_years", models.PositiveSmallIntegerField(default=4)), ("status", models.CharField(choices=[("active", "Active"), ("completed", "Completed")], default="active", max_length=12)), ("notes", models.TextField(blank=True)),
            ("deanery", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name="leadership_committees", to="core.deanery")),
            ("diocese", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name="leadership_committees", to="core.diocese")),
            ("outstation", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name="leadership_committees", to="core.outstation")),
            ("parish", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name="leadership_committees", to="core.parish")),
        ], options={"ordering": ["-term_start", "name"]}),
        migrations.CreateModel(name="LeadershipAppointment", fields=[
            ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)), ("created_at", models.DateTimeField(auto_now_add=True)), ("updated_at", models.DateTimeField(auto_now=True)),
            ("position", models.CharField(choices=[("chairman", "Chairman"), ("vice_chairman", "Vice Chairman"), ("secretary", "Secretary"), ("vice_secretary", "Vice Secretary"), ("treasurer", "Treasurer"), ("committee_member", "Committee Member")], max_length=24)), ("appointed_on", models.DateField(default=datetime.date.today)), ("notes", models.CharField(blank=True, max_length=255)),
            ("committee", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="appointments", to="governance.leadershipcommittee")),
            ("congregant", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="leadership_appointments", to="people.congregant")),
        ], options={"ordering": ["position", "congregant__last_name", "congregant__first_name"]}),
        migrations.AddConstraint(model_name="leadershipcommittee", constraint=models.CheckConstraint(condition=(models.Q(models.Q(("scope_type", "diocese"), ("diocese__isnull", False), ("deanery__isnull", True), ("parish__isnull", True), ("outstation__isnull", True)), models.Q(("scope_type", "deanery"), ("diocese__isnull", True), ("deanery__isnull", False), ("parish__isnull", True), ("outstation__isnull", True)), models.Q(("scope_type", "parish"), ("diocese__isnull", True), ("deanery__isnull", True), ("parish__isnull", False), ("outstation__isnull", True)), models.Q(("scope_type", "outstation"), ("diocese__isnull", True), ("deanery__isnull", True), ("parish__isnull", True), ("outstation__isnull", False)), _connector="OR")), name="leadership_exactly_one_scope")),
        migrations.AddConstraint(model_name="leadershipcommittee", constraint=models.UniqueConstraint(condition=models.Q(("scope_type", "diocese"), ("status", "active")), fields=("diocese",), name="one_active_diocese_committee")),
        migrations.AddConstraint(model_name="leadershipcommittee", constraint=models.UniqueConstraint(condition=models.Q(("scope_type", "deanery"), ("status", "active")), fields=("deanery",), name="one_active_deanery_committee")),
        migrations.AddConstraint(model_name="leadershipcommittee", constraint=models.UniqueConstraint(condition=models.Q(("scope_type", "parish"), ("status", "active")), fields=("parish",), name="one_active_parish_committee")),
        migrations.AddConstraint(model_name="leadershipcommittee", constraint=models.UniqueConstraint(condition=models.Q(("scope_type", "outstation"), ("status", "active")), fields=("outstation",), name="one_active_outstation_committee")),
        migrations.AddConstraint(model_name="leadershipappointment", constraint=models.UniqueConstraint(condition=models.Q(("position", "committee_member"), _negated=True), fields=("committee", "position"), name="one_holder_per_leadership_position")),
        migrations.AddConstraint(model_name="leadershipappointment", constraint=models.UniqueConstraint(fields=("committee", "congregant"), name="one_appointment_per_person_per_committee")),
    ]
