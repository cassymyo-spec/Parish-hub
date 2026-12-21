from datetime import date

from django.db import models

from core.models import Outstation, Parish, SyncModel


class Section(SyncModel):
    """A pastoral section or small Christian community inside the parish."""

    parish = models.ForeignKey(Parish, on_delete=models.CASCADE, related_name="sections")
    outstation = models.ForeignKey(Outstation, null=True, blank=True, on_delete=models.SET_NULL, related_name="sections")
    name = models.CharField(max_length=120)
    leader_name = models.CharField("Section leader", max_length=120, blank=True)

    class Meta:
        ordering = ["name"]
        constraints = [models.UniqueConstraint(fields=["parish", "name"], name="unique_section_name_per_parish")]

    def __str__(self):
        return self.name


class Family(SyncModel):
    parish = models.ForeignKey(Parish, on_delete=models.CASCADE, related_name="families")
    outstation = models.ForeignKey(Outstation, null=True, blank=True, on_delete=models.SET_NULL, related_name="families")
    section = models.ForeignKey(Section, null=True, blank=True, on_delete=models.SET_NULL, related_name="families")
    name = models.CharField("Family name", max_length=120)
    address = models.CharField(max_length=255, blank=True)
    phone = models.CharField(max_length=40, blank=True)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "families"

    def __str__(self):
        return f"{self.name} family"

    @property
    def head(self):
        return next((m for m in self.members.all() if m.relationship == Congregant.HEAD), None)


class Congregant(SyncModel):
    HEAD = "head"
    RELATIONSHIPS = [
        (HEAD, "Head of family"),
        ("spouse", "Spouse"),
        ("child", "Child"),
        ("relative", "Relative"),
        ("other", "Other"),
    ]
    GENDERS = [("M", "Male"), ("F", "Female")]
    STATUSES = [("active", "Active"), ("moved", "Moved away"), ("deceased", "Deceased")]

    parish = models.ForeignKey(Parish, on_delete=models.CASCADE, related_name="congregants")
    outstation = models.ForeignKey(Outstation, null=True, blank=True, on_delete=models.SET_NULL, related_name="congregants")
    section = models.ForeignKey(Section, null=True, blank=True, on_delete=models.SET_NULL, related_name="congregants")
    family = models.ForeignKey(Family, null=True, blank=True, on_delete=models.SET_NULL, related_name="members")

    first_name = models.CharField(max_length=80)
    last_name = models.CharField(max_length=80)
    gender = models.CharField(max_length=1, choices=GENDERS, blank=True)
    date_of_birth = models.DateField(null=True, blank=True)
    phone = models.CharField(max_length=40, blank=True)
    email = models.EmailField(blank=True)
    national_id = models.CharField("National ID", max_length=30, blank=True)
    occupation = models.CharField(max_length=80, blank=True)
    address = models.CharField(max_length=255, blank=True)
    relationship = models.CharField("Role in family", max_length=10, choices=RELATIONSHIPS, blank=True)
    status = models.CharField(max_length=10, choices=STATUSES, default="active")

    class Meta:
        ordering = ["last_name", "first_name"]

    def __str__(self):
        return self.full_name

    @property
    def full_name(self):
        return f"{self.first_name} {self.last_name}".strip()

    @property
    def choice_label(self):
        extra = f" (b. {self.date_of_birth.year})" if self.date_of_birth else ""
        where = f", {self.outstation.name}" if self.outstation_id else ""
        return f"{self.full_name}{extra}{where}"

    @property
    def lookup_meta(self):
        parts = []
        if self.date_of_birth:
            parts.append(f"Born {self.date_of_birth.year}")
        parts.append(self.outstation.name if self.outstation_id else "Main church")
        return " · ".join(parts)

    @property
    def initials(self):
        return f"{self.first_name[:1]}{self.last_name[:1]}".upper() or "?"

    @property
    def age(self):
        if not self.date_of_birth:
            return None
        today = date.today()
        dob = self.date_of_birth
        return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))


class MembershipEvent(SyncModel):
    """Append-only membership history used for reliable growth reporting.

    Events store a small identity snapshot so the audit trail remains readable
    if a congregant record is later removed. Status history begins at the
    migration baseline for existing records; earlier status changes cannot be
    reconstructed from the current Congregant row.
    """

    REGISTERED = "registered"
    STATUS_CHANGED = "status_changed"
    STATUS_BASELINE = "status_baseline"
    LOCATION_CHANGED = "location_changed"
    REMOVED = "removed"
    EVENT_TYPES = [
        (REGISTERED, "Registered"),
        (STATUS_CHANGED, "Status changed"),
        (STATUS_BASELINE, "Tracking baseline"),
        (LOCATION_CHANGED, "Location changed"),
        (REMOVED, "Record removed"),
    ]

    parish = models.ForeignKey("core.Parish", on_delete=models.PROTECT, related_name="membership_events")
    congregant_ref = models.UUIDField(null=True, blank=True)
    member_name = models.CharField(max_length=161)
    event_type = models.CharField(max_length=24, choices=EVENT_TYPES)
    effective_date = models.DateField(db_index=True)
    from_status = models.CharField(max_length=10, blank=True)
    to_status = models.CharField(max_length=10, blank=True)
    from_outstation_ref = models.UUIDField(null=True, blank=True)
    to_outstation_ref = models.UUIDField(null=True, blank=True)

    class Meta:
        ordering = ["effective_date", "created_at"]
        indexes = [
            models.Index(fields=["parish", "effective_date", "event_type"], name="people_memb_parish_date_idx"),
            models.Index(fields=["congregant_ref", "effective_date"], name="people_memb_ref_date_idx"),
        ]

    def __str__(self):
        return f"{self.member_name}: {self.get_event_type_display()} ({self.effective_date})"
