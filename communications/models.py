import uuid
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone
from core.models import Diocese, Deanery, Parish, Outstation

class Announcement(models.Model):
    DIOCESE, DEANERY, PARISH, OUTSTATION = "diocese", "deanery", "parish", "outstation"
    SCOPE_CHOICES = [(DIOCESE, "Diocese"), (DEANERY, "Deanery"), (PARISH, "Parish"), (OUTSTATION, "Outstation")]
    DRAFT, SCHEDULED, PUBLISHED, ARCHIVED = "draft", "scheduled", "published", "archived"
    STATUS_CHOICES = [(DRAFT, "Draft"), (SCHEDULED, "Scheduled"), (PUBLISHED, "Published"), (ARCHIVED, "Archived")]
    GENERAL, CIRCULAR, MEETING, URGENT = "general", "circular", "meeting", "urgent"
    CATEGORY_CHOICES = [(GENERAL, "General announcement"), (CIRCULAR, "Official circular"), (MEETING, "Meeting invitation"), (URGENT, "Urgent notice")]
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    title = models.CharField(max_length=180)
    body = models.TextField()
    category = models.CharField(max_length=12, choices=CATEGORY_CHOICES, default=GENERAL)
    scope_type = models.CharField(max_length=12, choices=SCOPE_CHOICES)
    diocese = models.ForeignKey(Diocese, null=True, blank=True, on_delete=models.CASCADE, related_name="announcements")
    deanery = models.ForeignKey(Deanery, null=True, blank=True, on_delete=models.CASCADE, related_name="announcements")
    parish = models.ForeignKey(Parish, null=True, blank=True, on_delete=models.CASCADE, related_name="announcements")
    outstation = models.ForeignKey(Outstation, null=True, blank=True, on_delete=models.CASCADE, related_name="announcements")
    meeting = models.ForeignKey("meetings.Meeting", null=True, blank=True, on_delete=models.SET_NULL, related_name="announcements")
    document = models.ForeignKey("records.Document", null=True, blank=True, on_delete=models.SET_NULL, related_name="announcements")
    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default=DRAFT)
    send_email = models.BooleanField(default=False)
    publish_at = models.DateTimeField(null=True, blank=True)
    published_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="created_announcements")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [models.CheckConstraint(condition=(
            models.Q(scope_type="diocese", diocese__isnull=False, deanery__isnull=True, parish__isnull=True, outstation__isnull=True)
            | models.Q(scope_type="deanery", diocese__isnull=True, deanery__isnull=False, parish__isnull=True, outstation__isnull=True)
            | models.Q(scope_type="parish", diocese__isnull=True, deanery__isnull=True, parish__isnull=False, outstation__isnull=True)
            | models.Q(scope_type="outstation", diocese__isnull=True, deanery__isnull=True, parish__isnull=True, outstation__isnull=False)
        ), name="announcement_exactly_one_scope")]

    def clean(self):
        fields = {"diocese": self.diocese_id, "deanery": self.deanery_id, "parish": self.parish_id, "outstation": self.outstation_id}
        if self.scope_type not in fields or not fields.get(self.scope_type) or sum(bool(v) for v in fields.values()) != 1:
            raise ValidationError("Select exactly one matching organisational audience.")
        if self.meeting_id:
            m = self.meeting
            if m.scope_type != self.scope_type or getattr(m, self.scope_type + "_id") != fields[self.scope_type]:
                raise ValidationError({"meeting": "The linked meeting must belong to the same organisational scope."})
        if self.document_id:
            d = self.document
            if d.scope_type != self.scope_type or getattr(d, self.scope_type + "_id") != fields[self.scope_type]:
                raise ValidationError({"document": "The linked document must belong to the same organisational scope."})

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    @property
    def parish_context(self):
        if self.parish_id: return self.parish
        if self.outstation_id: return self.outstation.parish
        return None

    @property
    def scope_object(self): return getattr(self, self.scope_type)

    def __str__(self): return self.title

class Notification(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    announcement = models.ForeignKey(Announcement, on_delete=models.CASCADE, related_name="notifications")
    recipient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="parish_notifications")
    delivered_at = models.DateTimeField(default=timezone.now)
    read_at = models.DateTimeField(null=True, blank=True)
    email_sent_at = models.DateTimeField(null=True, blank=True)
    email_error = models.CharField(max_length=300, blank=True)
    class Meta:
        ordering = ["-delivered_at"]
        constraints = [models.UniqueConstraint(fields=["announcement", "recipient"], name="unique_announcement_recipient")]

    def __str__(self): return f"{self.announcement.title} → {self.recipient}"
