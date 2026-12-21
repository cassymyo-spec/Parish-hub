import uuid
from pathlib import Path

from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator
from django.db import models
from django.utils import timezone

from core.models import Parish, SyncModel
from people.models import Congregant

CERTIFICATE_EXTENSIONS = ["pdf", "jpg", "jpeg", "png", "webp"]
CERTIFICATE_MAX_BYTES = 10 * 1024 * 1024
CERTIFICATE_TYPES = {
    ".pdf": "application/pdf",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}


def validate_certificate_size(file):
    if file.size > CERTIFICATE_MAX_BYTES:
        raise ValidationError("The certificate file must be 10 MB or smaller.")


def certificate_upload_to(instance, filename):
    ext = Path(filename).suffix.lower()
    return f"certificates/{instance.parish_id or 'parish'}/{uuid.uuid4().hex}{ext}"


class Certified(models.Model):
    """Adds an automatic certificate number like BAP-2026-0007, counted per parish and year."""

    PREFIX = "CRT"
    certificate_no = models.CharField(max_length=24, blank=True, editable=False)
    certificate_file = models.FileField(
        "Certificate copy",
        upload_to=certificate_upload_to,
        blank=True,
        validators=[FileExtensionValidator(CERTIFICATE_EXTENSIONS), validate_certificate_size],
    )

    class Meta:
        abstract = True

    @property
    def certificate_is_image(self):
        return bool(self.certificate_file) and Path(self.certificate_file.name).suffix.lower() in {
            ".jpg", ".jpeg", ".png", ".webp",
        }

    @property
    def certificate_content_type(self):
        return CERTIFICATE_TYPES.get(Path(self.certificate_file.name).suffix.lower(), "application/octet-stream")

    def save(self, *args, **kwargs):
        if not self.certificate_no:
            self.certificate_no = self._next_number()
        super().save(*args, **kwargs)

    def _next_number(self):
        year = (self.date or timezone.localdate()).year
        model = type(self)
        n = model.objects.filter(parish=self.parish, certificate_no__startswith=f"{self.PREFIX}-{year}-").count() + 1
        while True:
            number = f"{self.PREFIX}-{year}-{n:04d}"
            if not model.objects.filter(parish=self.parish, certificate_no=number).exists():
                return number
            n += 1


class Baptism(SyncModel, Certified):
    PREFIX = "BAP"
    parish = models.ForeignKey(Parish, on_delete=models.CASCADE, related_name="baptisms")
    congregant = models.OneToOneField(Congregant, on_delete=models.PROTECT, related_name="baptism")
    date = models.DateField()
    place = models.CharField("Place of baptism", max_length=160)
    minister = models.CharField("Baptised by", max_length=120)
    father_name = models.CharField("Father", max_length=120, blank=True)
    mother_name = models.CharField("Mother", max_length=120, blank=True)
    godparents = models.CharField(max_length=200, blank=True)
    register_no = models.CharField("Register / entry no.", max_length=40, blank=True)
    notes = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-date", "-created_at"]

    def __str__(self):
        return f"Baptism of {self.congregant.full_name}"


class Confirmation(SyncModel, Certified):
    PREFIX = "CON"
    parish = models.ForeignKey(Parish, on_delete=models.CASCADE, related_name="confirmations")
    congregant = models.OneToOneField(Congregant, on_delete=models.PROTECT, related_name="confirmation")
    date = models.DateField()
    place = models.CharField("Place of confirmation", max_length=160)
    minister = models.CharField("Confirmed by", max_length=120)
    confirmation_name = models.CharField(max_length=80, blank=True)
    sponsor = models.CharField(max_length=120, blank=True)
    register_no = models.CharField("Register / entry no.", max_length=40, blank=True)
    notes = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-date", "-created_at"]

    def __str__(self):
        return f"Confirmation of {self.congregant.full_name}"


class Marriage(SyncModel, Certified):
    PREFIX = "MAR"
    parish = models.ForeignKey(Parish, on_delete=models.CASCADE, related_name="marriages")
    groom = models.ForeignKey(Congregant, null=True, blank=True, on_delete=models.PROTECT, related_name="marriages_as_groom")
    bride = models.ForeignKey(Congregant, null=True, blank=True, on_delete=models.PROTECT, related_name="marriages_as_bride")
    groom_name = models.CharField(max_length=160, blank=True)
    bride_name = models.CharField(max_length=160, blank=True)
    date = models.DateField()
    place = models.CharField("Place of marriage", max_length=160)
    minister = models.CharField("Officiating minister", max_length=120)
    witnesses = models.CharField(max_length=200, blank=True)
    register_no = models.CharField("Register / entry no.", max_length=40, blank=True)
    notes = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-date", "-created_at"]

    def __str__(self):
        return f"Marriage of {self.groom_name} and {self.bride_name}"


class FirstCommunion(SyncModel, Certified):
    PREFIX = "COM"
    parish = models.ForeignKey(Parish, on_delete=models.CASCADE, related_name="first_communions")
    congregant = models.OneToOneField(Congregant, on_delete=models.PROTECT, related_name="first_communion")
    date = models.DateField()
    place = models.CharField("Place of first communion", max_length=160)
    minister = models.CharField("Administered by", max_length=120)
    register_no = models.CharField("Register / entry no.", max_length=40, blank=True)
    notes = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-date", "-created_at"]

    def __str__(self):
        return f"First communion of {self.congregant.full_name}"


class Ordination(SyncModel, Certified):
    PREFIX = "ORD"
    ORDERS = [("deacon", "Deacon"), ("priest", "Priest"), ("bishop", "Bishop")]
    parish = models.ForeignKey(Parish, on_delete=models.CASCADE, related_name="ordinations")
    congregant = models.ForeignKey(Congregant, on_delete=models.PROTECT, related_name="ordinations")
    order = models.CharField("Ordained as", max_length=10, choices=ORDERS)
    date = models.DateField()
    place = models.CharField("Place of ordination", max_length=160)
    minister = models.CharField("Ordained by", max_length=120)
    register_no = models.CharField("Register / entry no.", max_length=40, blank=True)
    notes = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-date", "-created_at"]
        constraints = [models.UniqueConstraint(fields=["congregant", "order"], name="one_ordination_per_order")]

    def __str__(self):
        return f"Ordination of {self.congregant.full_name} as {self.get_order_display().lower()}"
