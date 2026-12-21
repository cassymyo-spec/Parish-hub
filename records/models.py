import os
import uuid
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator
from django.db import models
from django.utils.text import slugify

from core.models import Diocese, Deanery, Parish, Outstation

ALLOWED_EXTENSIONS = ["pdf", "doc", "docx", "odt", "xls", "xlsx", "ppt", "pptx", "jpg", "jpeg", "png"]
MAX_FILE_SIZE = 20 * 1024 * 1024


def record_upload_path(instance, filename):
    suffix = Path(filename).suffix.lower()
    return f"private_records/{instance.document_id}/{uuid.uuid4().hex}{suffix}"


class Document(models.Model):
    DIOCESE, DEANERY, PARISH, OUTSTATION = "diocese", "deanery", "parish", "outstation"
    SCOPE_CHOICES = [(DIOCESE, "Diocese"), (DEANERY, "Deanery"), (PARISH, "Parish"), (OUTSTATION, "Outstation")]
    CATEGORIES = [
        ("constitution", "Constitution / Statutes"),
        ("policy", "Policy / Guideline"),
        ("circular", "Circular / Notice"),
        ("correspondence", "Official Correspondence"),
        ("minutes", "Approved Meeting Minutes"),
        ("report", "Report"),
        ("finance", "Financial Document"),
        ("safeguarding", "Safeguarding / Compliance"),
        ("other", "Other"),
    ]
    DRAFT, PUBLISHED, ARCHIVED = "draft", "published", "archived"
    STATUS_CHOICES = [(DRAFT, "Draft"), (PUBLISHED, "Published"), (ARCHIVED, "Archived")]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    title = models.CharField(max_length=200)
    reference_number = models.CharField(max_length=80, blank=True)
    category = models.CharField(max_length=20, choices=CATEGORIES, default="other")
    description = models.TextField(blank=True)
    scope_type = models.CharField(max_length=12, choices=SCOPE_CHOICES)
    diocese = models.ForeignKey(Diocese, null=True, blank=True, on_delete=models.CASCADE, related_name="official_documents")
    deanery = models.ForeignKey(Deanery, null=True, blank=True, on_delete=models.CASCADE, related_name="official_documents")
    parish = models.ForeignKey(Parish, null=True, blank=True, on_delete=models.CASCADE, related_name="official_documents")
    outstation = models.ForeignKey(Outstation, null=True, blank=True, on_delete=models.CASCADE, related_name="official_documents")
    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default=DRAFT)
    effective_date = models.DateField(null=True, blank=True)
    review_date = models.DateField(null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="created_official_documents")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at", "title"]
        constraints = [
            models.CheckConstraint(condition=(
                models.Q(scope_type="diocese", diocese__isnull=False, deanery__isnull=True, parish__isnull=True, outstation__isnull=True)
                | models.Q(scope_type="deanery", diocese__isnull=True, deanery__isnull=False, parish__isnull=True, outstation__isnull=True)
                | models.Q(scope_type="parish", diocese__isnull=True, deanery__isnull=True, parish__isnull=False, outstation__isnull=True)
                | models.Q(scope_type="outstation", diocese__isnull=True, deanery__isnull=True, parish__isnull=True, outstation__isnull=False)
            ), name="document_exactly_one_scope"),
        ]
        indexes = [models.Index(fields=["scope_type", "status"], name="records_doc_scope_status_idx"), models.Index(fields=["category", "updated_at"], name="records_doc_cat_updated_idx")]

    def clean(self):
        links = {"diocese": self.diocese_id, "deanery": self.deanery_id, "parish": self.parish_id, "outstation": self.outstation_id}
        if self.scope_type not in links or not links.get(self.scope_type) or sum(bool(value) for value in links.values()) != 1:
            raise ValidationError({"scope_type": "Select exactly one matching organisational level."})
        if self.deanery_id and self.diocese_id:
            raise ValidationError("A document must be attached to exactly one organisational level.")
        if self.review_date and self.effective_date and self.review_date < self.effective_date:
            raise ValidationError({"review_date": "Review date cannot be before the effective date."})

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

    @property
    def latest_version(self):
        return self.versions.order_by("-version_number").first()

    def __str__(self):
        return self.title


class DocumentVersion(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    document = models.ForeignKey(Document, on_delete=models.CASCADE, related_name="versions")
    version_number = models.PositiveIntegerField()
    file = models.FileField(upload_to=record_upload_path, validators=[FileExtensionValidator(ALLOWED_EXTENSIONS)])
    original_filename = models.CharField(max_length=255)
    content_type = models.CharField(max_length=120, blank=True)
    file_size = models.PositiveBigIntegerField(default=0)
    change_summary = models.CharField(max_length=500, blank=True)
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="uploaded_document_versions")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-version_number"]
        constraints = [models.UniqueConstraint(fields=["document", "version_number"], name="unique_document_version_number")]

    def clean(self):
        if self.file and self.file.size > MAX_FILE_SIZE:
            raise ValidationError({"file": "Files must be 20 MB or smaller."})
        if self.document_id and self.document.status == Document.ARCHIVED:
            raise ValidationError("Archived documents cannot receive new versions.")

    def save(self, *args, **kwargs):
        if self.pk and type(self).objects.filter(pk=self.pk).exists():
            raise ValidationError("Document versions are immutable. Upload a new version instead.")
        if self.file:
            self.original_filename = os.path.basename(self.file.name)[:255]
            self.file_size = self.file.size
            self.content_type = getattr(self.file, "content_type", "") or ""
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.document.title} v{self.version_number}"
