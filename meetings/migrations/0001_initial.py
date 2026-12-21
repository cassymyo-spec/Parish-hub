import uuid
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

class Migration(migrations.Migration):
    initial = True
    dependencies = [("core", "0004_deanery"), ("people", "0001_initial"), migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [
        migrations.CreateModel(name="Meeting", fields=[
            ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
            ("title", models.CharField(max_length=180)), ("meeting_type", models.CharField(blank=True, help_text="For example: Parish Council, Finance Committee or Annual General Meeting.", max_length=80)),
            ("scope_type", models.CharField(choices=[("diocese","Diocese"),("deanery","Deanery"),("parish","Parish"),("outstation","Outstation")], max_length=12)),
            ("starts_at", models.DateTimeField()), ("ends_at", models.DateTimeField(blank=True, null=True)), ("venue", models.CharField(blank=True, max_length=180)), ("description", models.TextField(blank=True)),
            ("status", models.CharField(choices=[("draft","Draft"),("scheduled","Scheduled"),("completed","Completed"),("cancelled","Cancelled")], default="scheduled", max_length=12)),
            ("created_at", models.DateTimeField(auto_now_add=True)), ("updated_at", models.DateTimeField(auto_now=True)),
            ("deanery", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name="meetings", to="core.deanery")),
            ("diocese", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name="meetings", to="core.diocese")),
            ("organizer", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="organised_meetings", to=settings.AUTH_USER_MODEL)),
            ("outstation", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name="meetings", to="core.outstation")),
            ("parish", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name="meetings", to="core.parish")),
        ], options={"ordering":["-starts_at"]}),
        migrations.AddConstraint(model_name="meeting", constraint=models.CheckConstraint(condition=(
            models.Q(scope_type="diocese", diocese__isnull=False, deanery__isnull=True, parish__isnull=True, outstation__isnull=True)
            | models.Q(scope_type="deanery", diocese__isnull=True, deanery__isnull=False, parish__isnull=True, outstation__isnull=True)
            | models.Q(scope_type="parish", diocese__isnull=True, deanery__isnull=True, parish__isnull=False, outstation__isnull=True)
            | models.Q(scope_type="outstation", diocese__isnull=True, deanery__isnull=True, parish__isnull=True, outstation__isnull=False)
        ), name="meeting_exactly_one_scope")),
        migrations.CreateModel(name="MeetingAgendaItem", fields=[
            ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)), ("order", models.PositiveSmallIntegerField(default=1)), ("title", models.CharField(max_length=180)), ("notes", models.TextField(blank=True)), ("created_at", models.DateTimeField(auto_now_add=True)),
            ("meeting", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="agenda_items", to="meetings.meeting")),
            ("presenter", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="agenda_presentations", to="people.congregant")),
        ], options={"ordering":["order","created_at"]}),
        migrations.CreateModel(name="MeetingAttendance", fields=[
            ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)), ("status", models.CharField(choices=[("present","Present"),("apology","Apology"),("absent","Absent")], default="present", max_length=10)), ("notes", models.CharField(blank=True,max_length=255)), ("recorded_at", models.DateTimeField(auto_now=True)),
            ("congregant", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="meeting_attendance", to="people.congregant")), ("meeting", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="attendance", to="meetings.meeting")),
        ], options={"ordering":["congregant__last_name","congregant__first_name"]}),
        migrations.CreateModel(name="MeetingMinutes", fields=[
            ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)), ("opening_prayer", models.TextField(blank=True)), ("proceedings", models.TextField(blank=True)), ("closing_prayer", models.TextField(blank=True)), ("approved_at", models.DateTimeField(blank=True,null=True)), ("version", models.PositiveSmallIntegerField(default=1)), ("updated_at", models.DateTimeField(auto_now=True)),
            ("approved_by", models.ForeignKey(blank=True,null=True,on_delete=django.db.models.deletion.SET_NULL,related_name="approved_meeting_minutes",to=settings.AUTH_USER_MODEL)), ("meeting", models.OneToOneField(on_delete=django.db.models.deletion.CASCADE,related_name="minutes",to="meetings.meeting")), ("prepared_by", models.ForeignKey(blank=True,null=True,on_delete=django.db.models.deletion.SET_NULL,related_name="prepared_meeting_minutes",to=settings.AUTH_USER_MODEL)),
        ]),
        migrations.CreateModel(name="MeetingMinutesRevision", fields=[
            ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)), ("version", models.PositiveSmallIntegerField()), ("opening_prayer", models.TextField(blank=True)), ("proceedings", models.TextField(blank=True)), ("closing_prayer", models.TextField(blank=True)), ("created_at", models.DateTimeField(auto_now_add=True)),
            ("created_by", models.ForeignKey(blank=True,null=True,on_delete=django.db.models.deletion.SET_NULL,related_name="meeting_minute_revisions",to=settings.AUTH_USER_MODEL)), ("meeting", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE,related_name="minute_revisions",to="meetings.meeting")),
        ], options={"ordering":["-version"]}),
        migrations.AddConstraint(model_name="meetingminutesrevision", constraint=models.UniqueConstraint(fields=("meeting","version"),name="unique_meeting_minutes_version")),
        migrations.CreateModel(name="Resolution", fields=[
            ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)), ("reference", models.CharField(max_length=40)), ("title", models.CharField(max_length=180)), ("decision", models.TextField()), ("outcome", models.CharField(choices=[("passed","Passed"),("rejected","Rejected"),("deferred","Deferred")],default="passed",max_length=12)), ("recorded_at", models.DateTimeField(auto_now_add=True)),
            ("meeting", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE,related_name="resolutions",to="meetings.meeting")), ("proposed_by", models.ForeignKey(blank=True,null=True,on_delete=django.db.models.deletion.SET_NULL,related_name="proposed_resolutions",to="people.congregant")),
        ], options={"ordering":["recorded_at"]}),
        migrations.CreateModel(name="ActionItem", fields=[
            ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)), ("title", models.CharField(max_length=180)), ("description", models.TextField(blank=True)), ("due_date", models.DateField(blank=True,null=True)), ("status", models.CharField(choices=[("pending","Pending"),("in_progress","In progress"),("completed","Completed"),("cancelled","Cancelled")],default="pending",max_length=12)), ("completed_at", models.DateTimeField(blank=True,null=True)), ("created_at", models.DateTimeField(auto_now_add=True)), ("updated_at", models.DateTimeField(auto_now=True)),
            ("assignee", models.ForeignKey(blank=True,null=True,on_delete=django.db.models.deletion.SET_NULL,related_name="assigned_meeting_actions",to="people.congregant")), ("meeting", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE,related_name="action_items",to="meetings.meeting")), ("resolution", models.ForeignKey(blank=True,null=True,on_delete=django.db.models.deletion.CASCADE,related_name="actions",to="meetings.resolution")),
        ]),
        migrations.AddConstraint(model_name="meetingagendaitem", constraint=models.UniqueConstraint(fields=("meeting","order"),name="unique_meeting_agenda_order")),
        migrations.AddConstraint(model_name="meetingattendance", constraint=models.UniqueConstraint(fields=("meeting","congregant"),name="unique_meeting_attendee")),
        migrations.AddConstraint(model_name="resolution", constraint=models.UniqueConstraint(fields=("meeting","reference"),name="unique_resolution_reference_per_meeting")),
    ]
