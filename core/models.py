import uuid

from django.db import models


class SyncModel(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class Parish(SyncModel):
    name = models.CharField(max_length=120)
    diocese = models.CharField(max_length=120, blank=True)
    address = models.CharField(max_length=255, blank=True)
    phone = models.CharField(max_length=40, blank=True)
    email = models.EmailField(blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "parishes"

    def __str__(self):
        return self.name


class Outstation(SyncModel):
    parish = models.ForeignKey(Parish, on_delete=models.CASCADE, related_name="outstations")
    name = models.CharField(max_length=120)
    code = models.CharField(max_length=12, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(fields=["parish", "name"], name="unique_outstation_name_per_parish"),
        ]

    def __str__(self):
        return self.name
