from django.db import models
from django.utils import timezone

from core.models import Parish, SyncModel
from people.models import Congregant


class Certified(models.Model):
    """Adds an automatic certificate number like BAP-2026-0007, counted per parish and year."""

    PREFIX = "CRT"
    certificate_no = models.CharField(max_length=24, blank=True, editable=False)

    class Meta:
        abstract = True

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
