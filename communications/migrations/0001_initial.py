import uuid
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models
from django.utils import timezone

class Migration(migrations.Migration):
    initial = True
    dependencies = [
        ("core", "0004_deanery"),
        ("meetings", "0001_initial"),
        ("records", "0001_initial"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]
    operations = [
        migrations.CreateModel(name="Announcement", fields=[
            ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
            ("title", models.CharField(max_length=180)), ("body", models.TextField()),
            ("category", models.CharField(choices=[("general", "General announcement"), ("circular", "Official circular"), ("meeting", "Meeting invitation"), ("urgent", "Urgent notice")], default="general", max_length=12)),
            ("scope_type", models.CharField(choices=[("diocese", "Diocese"), ("deanery", "Deanery"), ("parish", "Parish"), ("outstation", "Outstation")], max_length=12)),
            ("status", models.CharField(choices=[("draft", "Draft"), ("scheduled", "Scheduled"), ("published", "Published"), ("archived", "Archived")], default="draft", max_length=12)),
            ("send_email", models.BooleanField(default=False)), ("publish_at", models.DateTimeField(blank=True, null=True)), ("published_at", models.DateTimeField(blank=True, null=True)),
            ("created_at", models.DateTimeField(auto_now_add=True)), ("updated_at", models.DateTimeField(auto_now=True)),
            ("created_by", models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="created_announcements", to=settings.AUTH_USER_MODEL)),
            ("deanery", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name="announcements", to="core.deanery")),
            ("diocese", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name="announcements", to="core.diocese")),
            ("document", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="announcements", to="records.document")),
            ("meeting", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="announcements", to="meetings.meeting")),
            ("outstation", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name="announcements", to="core.outstation")),
            ("parish", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name="announcements", to="core.parish")),
        ], options={"ordering": ["-created_at"]}),
        migrations.AddConstraint(model_name="announcement", constraint=models.CheckConstraint(condition=(
            models.Q(scope_type="diocese", diocese__isnull=False, deanery__isnull=True, parish__isnull=True, outstation__isnull=True)
            | models.Q(scope_type="deanery", diocese__isnull=True, deanery__isnull=False, parish__isnull=True, outstation__isnull=True)
            | models.Q(scope_type="parish", diocese__isnull=True, deanery__isnull=True, parish__isnull=False, outstation__isnull=True)
            | models.Q(scope_type="outstation", diocese__isnull=True, deanery__isnull=True, parish__isnull=True, outstation__isnull=False)
        ), name="announcement_exactly_one_scope")),
        migrations.CreateModel(name="Notification", fields=[
            ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
            ("delivered_at", models.DateTimeField(default=timezone.now)), ("read_at", models.DateTimeField(blank=True, null=True)), ("email_sent_at", models.DateTimeField(blank=True, null=True)), ("email_error", models.CharField(blank=True, max_length=300)),
            ("announcement", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="notifications", to="communications.announcement")),
            ("recipient", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="parish_notifications", to=settings.AUTH_USER_MODEL)),
        ], options={"ordering": ["-delivered_at"]}),
        migrations.AddConstraint(model_name="notification", constraint=models.UniqueConstraint(fields=("announcement", "recipient"), name="unique_announcement_recipient")),
    ]
