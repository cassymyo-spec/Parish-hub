from datetime import date
from django.core.exceptions import ValidationError
from django.db import models
from core.models import Deanery, Diocese, Outstation, Parish, SyncModel
from people.models import Congregant


class GovernanceSettings(models.Model):
    """Global governance policy. New terms use the configured duration."""
    tenure_years = models.PositiveSmallIntegerField(default=4)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name_plural = "governance settings"

    def clean(self):
        if self.pk not in (None, 1):
            raise ValidationError("Only one global governance settings record is supported.")
        if not 1 <= self.tenure_years <= 12:
            raise ValidationError({"tenure_years": "Tenure must be between 1 and 12 years."})

    def save(self, *args, **kwargs):
        self.pk = 1
        self.full_clean()
        return super().save(*args, **kwargs)

    @classmethod
    def load(cls):
        # Do not attempt a write during ordinary page rendering: this table is
        # protected by RLS and only platform administrators may change policy.
        return cls.objects.filter(pk=1).first() or cls(pk=1, tenure_years=4)


class LeadershipCommittee(SyncModel):
    DIOCESE = "diocese"
    DEANERY = "deanery"
    PARISH = "parish"
    OUTSTATION = "outstation"
    SCOPE_CHOICES = [(DIOCESE, "Diocese"), (DEANERY, "Deanery"), (PARISH, "Parish"), (OUTSTATION, "Outstation")]
    ACTIVE = "active"
    COMPLETED = "completed"
    STATUS_CHOICES = [(ACTIVE, "Active"), (COMPLETED, "Completed")]

    name = models.CharField(max_length=120, default="Leadership Committee")
    scope_type = models.CharField(max_length=12, choices=SCOPE_CHOICES)
    diocese = models.ForeignKey(Diocese, null=True, blank=True, on_delete=models.CASCADE, related_name="leadership_committees")
    deanery = models.ForeignKey(Deanery, null=True, blank=True, on_delete=models.CASCADE, related_name="leadership_committees")
    parish = models.ForeignKey(Parish, null=True, blank=True, on_delete=models.CASCADE, related_name="leadership_committees")
    outstation = models.ForeignKey(Outstation, null=True, blank=True, on_delete=models.CASCADE, related_name="leadership_committees")
    term_start = models.DateField(default=date.today)
    term_end = models.DateField(blank=True)
    tenure_years = models.PositiveSmallIntegerField(null=True, blank=True, default=None)
    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default=ACTIVE)
    completed_on = models.DateField(null=True, blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-term_start", "name"]
        constraints = [
            models.CheckConstraint(condition=(
                models.Q(scope_type="diocese", diocese__isnull=False, deanery__isnull=True, parish__isnull=True, outstation__isnull=True)
                | models.Q(scope_type="deanery", diocese__isnull=True, deanery__isnull=False, parish__isnull=True, outstation__isnull=True)
                | models.Q(scope_type="parish", diocese__isnull=True, deanery__isnull=True, parish__isnull=False, outstation__isnull=True)
                | models.Q(scope_type="outstation", diocese__isnull=True, deanery__isnull=True, parish__isnull=True, outstation__isnull=False)
            ), name="leadership_exactly_one_scope"),
            models.UniqueConstraint(fields=["diocese"], condition=models.Q(scope_type="diocese", status="active"), name="one_active_diocese_committee"),
            models.UniqueConstraint(fields=["deanery"], condition=models.Q(scope_type="deanery", status="active"), name="one_active_deanery_committee"),
            models.UniqueConstraint(fields=["parish"], condition=models.Q(scope_type="parish", status="active"), name="one_active_parish_committee"),
            models.UniqueConstraint(fields=["outstation"], condition=models.Q(scope_type="outstation", status="active"), name="one_active_outstation_committee"),
        ]

    def clean(self):
        errors = {}
        scope = {"diocese": self.diocese_id, "deanery": self.deanery_id, "parish": self.parish_id, "outstation": self.outstation_id}
        expected = self.scope_type
        if expected not in scope or not scope.get(expected) or sum(bool(v) for v in scope.values()) != 1:
            errors["scope_type"] = "Select exactly one matching organisational level."
        if self.deanery_id and self.diocese_id and self.diocese_id != self.deanery.diocese_id:
            errors["diocese"] = "The deanery belongs to another diocese."
        if self.parish_id and self.deanery_id and self.parish.deanery_id != self.deanery_id:
            errors["parish"] = "The parish does not belong to this deanery."
        if self.outstation_id and self.parish_id and self.outstation.parish_id != self.parish_id:
            errors["outstation"] = "The outstation does not belong to this parish."
        if self.term_end and self.term_end <= self.term_start:
            errors["term_end"] = "The term end date must be after the start date."
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        if self.tenure_years is None:
            self.tenure_years = GovernanceSettings.load().tenure_years
        if self.status == self.COMPLETED and self.completed_on is None:
            self.completed_on = date.today()
            if kwargs.get("update_fields") is not None:
                kwargs["update_fields"] = set(kwargs["update_fields"]) | {"completed_on"}
        if not self.term_end and self.term_start:
            try:
                self.term_end = self.term_start.replace(year=self.term_start.year + self.tenure_years)
            except ValueError:  # Leap day: use the last day of February.
                self.term_end = self.term_start.replace(year=self.term_start.year + self.tenure_years, day=28)
        self.full_clean()
        return super().save(*args, **kwargs)

    @property
    def is_expired(self):
        return bool(self.term_end and self.term_end < date.today())

    @property
    def days_remaining(self):
        if not self.term_end:
            return None
        return (self.term_end - date.today()).days

    @property
    def scope_object(self):
        return getattr(self, self.scope_type)

    @property
    def scope_label(self):
        return str(self.scope_object)

    def __str__(self):
        return f"{self.name} — {self.scope_label}"


class LeadershipAppointment(SyncModel):
    CHAIRMAN = "chairman"
    VICE_CHAIRMAN = "vice_chairman"
    SECRETARY = "secretary"
    VICE_SECRETARY = "vice_secretary"
    TREASURER = "treasurer"
    MEMBER = "committee_member"
    POSITION_CHOICES = [
        (CHAIRMAN, "Chairman"), (VICE_CHAIRMAN, "Vice Chairman"),
        (SECRETARY, "Secretary"), (VICE_SECRETARY, "Vice Secretary"),
        (TREASURER, "Treasurer"), (MEMBER, "Committee Member"),
    ]
    committee = models.ForeignKey(LeadershipCommittee, on_delete=models.CASCADE, related_name="appointments")
    congregant = models.ForeignKey(Congregant, on_delete=models.PROTECT, related_name="leadership_appointments")
    position = models.CharField(max_length=24, choices=POSITION_CHOICES)
    appointed_on = models.DateField(default=date.today)
    notes = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["position", "congregant__last_name", "congregant__first_name"]
        constraints = [
            models.UniqueConstraint(fields=["committee", "position"], condition=~models.Q(position="committee_member"), name="one_holder_per_leadership_position"),
            models.UniqueConstraint(fields=["committee", "congregant"], name="one_appointment_per_person_per_committee"),
        ]

    def clean(self):
        if not self.committee_id or not self.congregant_id:
            return
        c = self.committee
        person = self.congregant
        if not c or not person:
            return
        valid = False
        if c.scope_type == LeadershipCommittee.DIOCESE:
            valid = person.parish.diocese_id == c.diocese_id
        elif c.scope_type == LeadershipCommittee.DEANERY:
            valid = person.parish.deanery_id == c.deanery_id
        elif c.scope_type == LeadershipCommittee.PARISH:
            valid = person.parish_id == c.parish_id
        elif c.scope_type == LeadershipCommittee.OUTSTATION:
            valid = person.outstation_id == c.outstation_id
        if not valid:
            raise ValidationError({"congregant": "The selected person must belong to this organisational area."})
        if c.status != LeadershipCommittee.ACTIVE:
            raise ValidationError({"committee": "Appointments cannot be added to a completed committee."})
        if c.term_start and self.appointed_on < c.term_start:
            raise ValidationError({"appointed_on": "The appointment date cannot be before the committee term starts."})
        if c.term_end and self.appointed_on > c.term_end:
            raise ValidationError({"appointed_on": "The appointment date cannot be after the committee term ends."})

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.get_position_display()} — {self.congregant}"
