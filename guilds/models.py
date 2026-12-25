from django.db import models
from django.db.models.signals import m2m_changed
from django.dispatch import receiver
from django.core.exceptions import ValidationError
from django.db.models import Q
from governance.models import LeadershipAppointment
from core.models import Parish, SyncModel
from people.models import Congregant


class Guild(SyncModel):
    AGE_GROUPS = [
        ("children", "Children"), ("youth", "Youth"),
        ("young_adults", "Young adults"), ("adults", "Adults"),
        ("mixed", "All ages / mixed"),
    ]
    parish = models.ForeignKey(Parish, on_delete=models.CASCADE, related_name="guilds")
    name = models.CharField(max_length=120)
    advisors = models.ManyToManyField(Congregant, blank=True, related_name="advised_guilds")
    treasurers = models.ManyToManyField("accounts.User", blank=True, related_name="treasurer_of")
    age_group = models.CharField(max_length=20, choices=AGE_GROUPS, default="mixed")
    description = models.TextField(blank=True)
    leader = models.CharField(max_length=120, blank=True)
    meeting_day = models.CharField(max_length=80, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        constraints = [models.UniqueConstraint(fields=["parish", "name"], name="unique_guild_name_per_parish")]

    def __str__(self):
        return self.name

    @property
    def member_count(self):
        return self.memberships.filter(status="active").count()


class GuildMembership(SyncModel):
    ACTIVE = "active"
    TRANSFERRED = "transferred"
    LEFT = "left"
    STATUS = [(ACTIVE, "Active"), (TRANSFERRED, "Transferred"), (LEFT, "Left")]
    parish = models.ForeignKey(Parish, on_delete=models.CASCADE, related_name="guild_memberships")
    congregant = models.ForeignKey(Congregant, on_delete=models.PROTECT, related_name="guild_memberships")
    guild = models.ForeignKey(Guild, on_delete=models.PROTECT, related_name="memberships")
    joined_on = models.DateField()
    ended_on = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=16, choices=STATUS, default=ACTIVE)
    notes = models.CharField(max_length=255, blank=True)
    changed_by = models.ForeignKey("accounts.User", null=True, blank=True, on_delete=models.SET_NULL)

    class Meta:
        ordering = ["-joined_on", "congregant__last_name"]
        constraints = [models.UniqueConstraint(fields=["congregant"], condition=Q(status="active"), name="one_active_guild_per_congregant")]

    def __str__(self):
        return f"{self.congregant} — {self.guild}"


@receiver(m2m_changed, sender=Guild.advisors.through)
def enforce_advisor_tenant(sender, instance, action, reverse, pk_set, **kwargs):
    if action != "pre_add" or not pk_set:
        return
    if reverse:
        if Guild.objects.filter(pk__in=pk_set).exclude(parish_id=instance.parish_id).exists():
            raise ValidationError("A congregant can only advise guilds in their own parish.")
    elif Congregant.objects.filter(pk__in=pk_set).exclude(parish_id=instance.parish_id).exists():
        raise ValidationError("Guild advisors must belong to the same parish.")


class GuildTerm(SyncModel):
    """A guild's own leadership term, like a parish leadership committee."""
    ACTIVE = "active"
    COMPLETED = "completed"
    parish = models.ForeignKey(Parish, on_delete=models.CASCADE, related_name="guild_terms")
    guild = models.ForeignKey(Guild, on_delete=models.CASCADE, related_name="terms")
    term_start = models.DateField()
    term_end = models.DateField()
    status = models.CharField(max_length=12, choices=[(ACTIVE, "Active"), (COMPLETED, "Completed")], default=ACTIVE)
    completed_on = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ["-term_start"]
        constraints = [models.UniqueConstraint(fields=["guild"], condition=Q(status="active"), name="one_active_term_per_guild")]


class GuildOfficer(SyncModel):
    parish = models.ForeignKey(Parish, on_delete=models.CASCADE, related_name="guild_officers")
    term = models.ForeignKey(GuildTerm, on_delete=models.CASCADE, related_name="officers")
    congregant = models.ForeignKey(Congregant, on_delete=models.PROTECT, related_name="guild_offices")
    position = models.CharField(max_length=24, choices=LeadershipAppointment.POSITION_CHOICES)

    class Meta:
        ordering = ["position", "congregant__last_name"]
        constraints = [
            models.UniqueConstraint(fields=["term", "position"], condition=~Q(position="committee_member"), name="one_holder_per_guild_position"),
            models.UniqueConstraint(fields=["term", "congregant"], name="one_guild_office_per_person"),
        ]
