import uuid

from django.conf import settings
from django.db import models


class SyncModel(models.Model):
    """UUID-backed model with a shared same-parish foreign-key invariant.

    Forms still validate user input, but model saves also reject cross-parish
    relationships so imports, scripts and background jobs cannot silently
    connect records belonging to different parishes.
    """
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True

    def validate_tenant_links(self):
        from django.core.exceptions import ValidationError

        tenant_id = getattr(self, "parish_id", None)
        if tenant_id is None:
            return
        errors = {}
        for field in self._meta.concrete_fields:
            if not isinstance(field, models.ForeignKey) or field.name == "parish":
                continue
            if getattr(self, field.attname, None) is None:
                continue
            # Users may hold multiple parish memberships; their profile's
            # currently selected parish is not their tenant identity.
            if field.related_model._meta.label_lower == "accounts.user":
                continue
            related = getattr(self, field.name)
            related_tenant = getattr(related, "parish_id", None)
            if related_tenant is not None and related_tenant != tenant_id:
                errors[field.name] = "This record must belong to the same parish."
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        self.validate_tenant_links()
        return super().save(*args, **kwargs)


class Diocese(SyncModel):
    name = models.CharField(max_length=120, unique=True)
    overseers = models.ManyToManyField(settings.AUTH_USER_MODEL, blank=True, related_name="dioceses")

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class Deanery(SyncModel):
    diocese = models.ForeignKey(Diocese, on_delete=models.PROTECT, related_name="deaneries")
    name = models.CharField(max_length=120)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["diocese__name", "name"]
        constraints = [
            models.UniqueConstraint(fields=["diocese", "name"], name="unique_deanery_name_per_diocese"),
        ]

    def __str__(self):
        return f"{self.name} ({self.diocese.name})"


class Parish(SyncModel):
    name = models.CharField(max_length=120)
    # diocese is retained for compatibility with existing reporting and overseer
    # queries. New writes derive it from deanery in save().
    diocese = models.ForeignKey(Diocese, null=True, blank=True, on_delete=models.PROTECT, related_name="parishes")
    deanery = models.ForeignKey(Deanery, null=True, blank=True, on_delete=models.PROTECT, related_name="parishes")
    address = models.CharField(max_length=255, blank=True)
    phone = models.CharField(max_length=40, blank=True)
    email = models.EmailField(blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "parishes"

    def save(self, *args, **kwargs):
        if self.deanery_id:
            self.diocese_id = self.deanery.diocese_id
            if kwargs.get("update_fields") is not None:
                kwargs["update_fields"] = set(kwargs["update_fields"]) | {"diocese", "updated_at"}
        super().save(*args, **kwargs)

    def clean(self):
        from django.core.exceptions import ValidationError
        if self.deanery_id and self.diocese_id and self.deanery.diocese_id != self.diocese_id:
            raise ValidationError({"deanery": "The selected deanery must belong to the parish's diocese."})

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


class EmailSettings(models.Model):
    SECURITY_NONE = "none"
    SECURITY_TLS = "tls"
    SECURITY_SSL = "ssl"
    SECURITY_CHOICES = [
        (SECURITY_TLS, "TLS (STARTTLS)"),
        (SECURITY_SSL, "SSL"),
        (SECURITY_NONE, "None"),
    ]

    host = models.CharField(max_length=255, blank=True)
    port = models.PositiveIntegerField(default=587)
    security = models.CharField(max_length=4, choices=SECURITY_CHOICES, default=SECURITY_TLS)
    username = models.CharField(max_length=255, blank=True)
    password_encrypted = models.TextField(blank=True)
    from_name = models.CharField(max_length=120, blank=True)
    from_email = models.EmailField(blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name_plural = "email settings"

    @classmethod
    def load(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    @property
    def is_configured(self):
        return bool(self.host and self.from_email)

    @property
    def password(self):
        from .crypto import decrypt

        return decrypt(self.password_encrypted)

    def set_password(self, raw):
        from .crypto import encrypt

        self.password_encrypted = encrypt(raw) if raw else ""

    @property
    def from_address(self):
        from email.utils import formataddr

        return formataddr((self.from_name, self.from_email)) if self.from_name else self.from_email
