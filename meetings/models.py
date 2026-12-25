import uuid
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from core.models import Diocese, Deanery, Parish, Outstation
from people.models import Congregant


def person_in_meeting_scope(meeting, person):
    if meeting.scope_type == "parish": return person.parish_id == meeting.parish_id
    if meeting.scope_type == "outstation": return person.outstation_id == meeting.outstation_id
    if meeting.scope_type == "deanery": return person.parish.deanery_id == meeting.deanery_id
    if meeting.scope_type == "diocese": return person.parish.diocese_id == meeting.diocese_id
    return False


class Meeting(models.Model):
    DIOCESE, DEANERY, PARISH, OUTSTATION = "diocese", "deanery", "parish", "outstation"
    SCOPE_CHOICES = [(DIOCESE, "Diocese"), (DEANERY, "Deanery"), (PARISH, "Parish"), (OUTSTATION, "Outstation")]
    DRAFT, SCHEDULED, COMPLETED, CANCELLED = "draft", "scheduled", "completed", "cancelled"
    STATUS_CHOICES = [(DRAFT, "Draft"), (SCHEDULED, "Scheduled"), (COMPLETED, "Completed"), (CANCELLED, "Cancelled")]
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    title = models.CharField(max_length=180)
    meeting_type = models.CharField(max_length=80, blank=True, help_text="For example: Parish Council, Finance Committee or Annual General Meeting.")
    scope_type = models.CharField(max_length=12, choices=SCOPE_CHOICES)
    diocese = models.ForeignKey(Diocese, null=True, blank=True, on_delete=models.CASCADE, related_name="meetings")
    deanery = models.ForeignKey(Deanery, null=True, blank=True, on_delete=models.CASCADE, related_name="meetings")
    parish = models.ForeignKey(Parish, null=True, blank=True, on_delete=models.CASCADE, related_name="meetings")
    outstation = models.ForeignKey(Outstation, null=True, blank=True, on_delete=models.CASCADE, related_name="meetings")
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField(null=True, blank=True)
    venue = models.CharField(max_length=180, blank=True)
    description = models.TextField(blank=True)
    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default=SCHEDULED)
    organizer = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="organised_meetings")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-starts_at"]
        constraints = [models.CheckConstraint(condition=(
            models.Q(scope_type="diocese", diocese__isnull=False, deanery__isnull=True, parish__isnull=True, outstation__isnull=True)
            | models.Q(scope_type="deanery", diocese__isnull=True, deanery__isnull=False, parish__isnull=True, outstation__isnull=True)
            | models.Q(scope_type="parish", diocese__isnull=True, deanery__isnull=True, parish__isnull=False, outstation__isnull=True)
            | models.Q(scope_type="outstation", diocese__isnull=True, deanery__isnull=True, parish__isnull=True, outstation__isnull=False)
        ), name="meeting_exactly_one_scope")]

    def clean(self):
        links = {"diocese": self.diocese_id, "deanery": self.deanery_id, "parish": self.parish_id, "outstation": self.outstation_id}
        if self.scope_type not in links or not links.get(self.scope_type) or sum(bool(v) for v in links.values()) != 1:
            raise ValidationError({"scope_type": "Select exactly one matching organisational level."})
        if self.ends_at and self.ends_at <= self.starts_at:
            raise ValidationError({"ends_at": "The end time must be after the start time."})

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    @property
    def scope_object(self):
        return getattr(self, self.scope_type)

    @property
    def scope_label(self):
        return str(self.scope_object)

    @property
    def parish_context(self):
        if self.parish_id:
            return self.parish
        if self.outstation_id:
            return self.outstation.parish
        return None

    def __str__(self):
        return self.title


class MeetingAgendaItem(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    meeting = models.ForeignKey(Meeting, on_delete=models.CASCADE, related_name="agenda_items")
    order = models.PositiveSmallIntegerField(default=1)
    title = models.CharField(max_length=180)
    notes = models.TextField(blank=True)
    presenter = models.ForeignKey(Congregant, null=True, blank=True, on_delete=models.SET_NULL, related_name="agenda_presentations")
    created_at = models.DateTimeField(auto_now_add=True)
    def clean(self):
        if self.presenter_id and self.meeting_id and not person_in_meeting_scope(self.meeting, self.presenter):
            raise ValidationError({"presenter": "The presenter must belong to this meeting's organisational area."})

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    class Meta:
        ordering = ["order", "created_at"]
        constraints = [models.UniqueConstraint(fields=["meeting", "order"], name="unique_meeting_agenda_order")]


class MeetingAttendance(models.Model):
    PRESENT, APOLOGY, ABSENT = "present", "apology", "absent"
    STATUS_CHOICES = [(PRESENT, "Present"), (APOLOGY, "Apology"), (ABSENT, "Absent")]
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    meeting = models.ForeignKey(Meeting, on_delete=models.CASCADE, related_name="attendance")
    congregant = models.ForeignKey(Congregant, on_delete=models.PROTECT, related_name="meeting_attendance")
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default=PRESENT)
    notes = models.CharField(max_length=255, blank=True)
    recorded_at = models.DateTimeField(auto_now=True)
    class Meta:
        ordering = ["congregant__last_name", "congregant__first_name"]
        constraints = [models.UniqueConstraint(fields=["meeting", "congregant"], name="unique_meeting_attendee")]

    def clean(self):
        if not self.meeting_id or not self.congregant_id:
            return
        if not person_in_meeting_scope(self.meeting, self.congregant):
            raise ValidationError({"congregant": "The attendee must belong to this meeting's organisational area."})

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)


class MeetingMinutes(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    meeting = models.OneToOneField(Meeting, on_delete=models.CASCADE, related_name="minutes")
    opening_prayer = models.TextField(blank=True)
    proceedings = models.TextField(blank=True)
    closing_prayer = models.TextField(blank=True)
    prepared_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="prepared_meeting_minutes")
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="approved_meeting_minutes")
    approved_at = models.DateTimeField(null=True, blank=True)
    version = models.PositiveSmallIntegerField(default=1)
    updated_at = models.DateTimeField(auto_now=True)


class MeetingMinutesRevision(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    meeting = models.ForeignKey(Meeting, on_delete=models.CASCADE, related_name="minute_revisions")
    version = models.PositiveSmallIntegerField()
    opening_prayer = models.TextField(blank=True)
    proceedings = models.TextField(blank=True)
    closing_prayer = models.TextField(blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="meeting_minute_revisions")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-version"]
        constraints = [models.UniqueConstraint(fields=["meeting", "version"], name="unique_meeting_minutes_version")]

    def save(self, *args, **kwargs):
        if self.pk and type(self).objects.filter(pk=self.pk).exists():
            raise ValidationError("Meeting minute revisions are immutable.")
        self.full_clean()
        return super().save(*args, **kwargs)


class Resolution(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    meeting = models.ForeignKey(Meeting, on_delete=models.CASCADE, related_name="resolutions")
    reference = models.CharField(max_length=40)
    title = models.CharField(max_length=180)
    decision = models.TextField()
    proposed_by = models.ForeignKey(Congregant, null=True, blank=True, on_delete=models.SET_NULL, related_name="proposed_resolutions")
    outcome = models.CharField(max_length=12, choices=[("passed", "Passed"), ("rejected", "Rejected"), ("deferred", "Deferred")], default="passed")
    recorded_at = models.DateTimeField(auto_now_add=True)
    def clean(self):
        if self.proposed_by_id and self.meeting_id and not person_in_meeting_scope(self.meeting, self.proposed_by):
            raise ValidationError({"proposed_by": "The proposer must belong to this meeting's organisational area."})

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    class Meta:
        ordering = ["recorded_at"]
        constraints = [models.UniqueConstraint(fields=["meeting", "reference"], name="unique_resolution_reference_per_meeting")]


class ActionItem(models.Model):
    PENDING, IN_PROGRESS, COMPLETED, CANCELLED = "pending", "in_progress", "completed", "cancelled"
    STATUS_CHOICES = [(PENDING, "Pending"), (IN_PROGRESS, "In progress"), (COMPLETED, "Completed"), (CANCELLED, "Cancelled")]
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    resolution = models.ForeignKey(Resolution, null=True, blank=True, on_delete=models.CASCADE, related_name="actions")
    meeting = models.ForeignKey(Meeting, on_delete=models.CASCADE, related_name="action_items")
    title = models.CharField(max_length=180)
    description = models.TextField(blank=True)
    assignee = models.ForeignKey(Congregant, null=True, blank=True, on_delete=models.SET_NULL, related_name="assigned_meeting_actions")
    due_date = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default=PENDING)
    completed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def clean(self):
        if self.resolution_id and self.resolution.meeting_id != self.meeting_id:
            raise ValidationError({"resolution": "The resolution must belong to this meeting."})
        if self.assignee_id and self.meeting_id and not person_in_meeting_scope(self.meeting, self.assignee):
            raise ValidationError({"assignee": "The assignee must belong to this meeting's organisational area."})

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)
