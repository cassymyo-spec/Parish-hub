import uuid

from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.db import models
from django.db.models.signals import m2m_changed, post_delete, post_save
from django.dispatch import receiver
from django.utils import timezone
from django.utils.functional import cached_property

from core.models import Deanery, Diocese, Outstation, Parish, SyncModel

from .permissions import ALL_CODES


class Role(SyncModel):
    parish = models.ForeignKey(Parish, null=True, blank=True, on_delete=models.CASCADE, related_name="roles")
    name = models.CharField(max_length=60)
    description = models.CharField(max_length=200, blank=True)
    permissions = models.JSONField(default=list, blank=True)
    grants_all = models.BooleanField(default=False)
    is_system = models.BooleanField(default=False)

    class Meta:
        ordering = ["-grants_all", "name"]
        constraints = [
            models.UniqueConstraint(fields=["parish", "name"], name="uniq_role_per_parish"),
            models.UniqueConstraint(fields=["name"], condition=models.Q(parish=None), name="uniq_shared_role"),
        ]

    @classmethod
    def available(cls, parish):
        roles = cls.objects.filter(models.Q(parish=None) | models.Q(parish=parish))
        if parish:
            # A parish's own version of a default role replaces the shared one.
            edited = cls.objects.filter(parish=parish, is_system=True).values("name")
            roles = roles.exclude(parish=None, name__in=edited)
        return roles

    def __str__(self):
        return self.name

    @property
    def codes(self):
        if self.grants_all:
            return set(ALL_CODES)
        return set(self.permissions) & set(ALL_CODES)


class UserManager(BaseUserManager):
    use_in_migrations = True

    def _create(self, email, password, **extra):
        if not email:
            raise ValueError("An email address is required.")
        user = self.model(email=self.normalize_email(email).lower(), **extra)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra):
        extra.setdefault("is_staff", False)
        extra.setdefault("is_superuser", False)
        return self._create(email, password, **extra)

    def create_superuser(self, email, password=None, **extra):
        extra.setdefault("is_staff", True)
        extra.setdefault("is_superuser", True)
        return self._create(email, password, **extra)


class User(AbstractBaseUser, PermissionsMixin):
    CLERGY_TITLES = [
        ("bishop", "Bishop"),
        ("parish_priest", "Parish Priest"),
        ("assistant_priest", "Assistant Priest"),
        ("priest", "Priest"),
        ("deacon", "Deacon"),
    ]

    USER_TYPES = [
        ("clergy", "Clergy"),
        ("parish_council", "Parish Council"),
        ("staff", "Staff"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField(unique=True)
    first_name = models.CharField(max_length=80)
    last_name = models.CharField(max_length=80)
    phone = models.CharField(max_length=40, blank=True)

    user_type = models.CharField(max_length=20, choices=USER_TYPES, default="staff")
    is_clergy = models.BooleanField(default=False)  # kept in sync with user_type on save
    clergy_title = models.CharField(max_length=20, choices=CLERGY_TITLES, blank=True)
    position = models.CharField(max_length=80, blank=True)

    parish = models.ForeignKey(Parish, null=True, blank=True, on_delete=models.PROTECT, related_name="users")
    outstations = models.ManyToManyField(Outstation, blank=True, related_name="users")
    main_church_access = models.BooleanField(default=False)
    role = models.ForeignKey(Role, null=True, blank=True, on_delete=models.PROTECT, related_name="users")

    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    must_change_password = models.BooleanField(default=False)
    date_joined = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    objects = UserManager()
    membership = None
    parish_choices = ()
    oversight = False

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["first_name", "last_name"]

    class Meta:
        ordering = ["last_name", "first_name"]

    def __str__(self):
        return self.full_name

    def save(self, *args, **kwargs):
        self.email = self.email.lower()
        self.is_clergy = self.user_type == "clergy"
        if self.oversight and not kwargs.get("update_fields"):
            # A parish being overseen is never saved as the user's own.
            skip = {"parish", "role", "main_church_access"}
            kwargs["update_fields"] = [f.name for f in self._meta.concrete_fields if not f.primary_key and f.name not in skip]
        super().save(*args, **kwargs)

    @property
    def full_name(self):
        return f"{self.first_name} {self.last_name}".strip()

    @property
    def short_name(self):
        return self.first_name

    @property
    def initials(self):
        return f"{self.first_name[:1]}{self.last_name[:1]}".upper() or "?"

    @property
    def standing(self):
        if self.user_type == "clergy":
            return self.get_clergy_title_display() or "Clergy"
        if self.user_type == "parish_council":
            return self.position or "Parish Council"
        return self.position or "Staff"

    @cached_property
    def permission_codes(self):
        if self.is_superuser:
            return set(ALL_CODES)
        return self.role.codes if self.role_id else set()

    def can(self, code):
        if code.startswith("settings.") and not self.is_superuser:
            return False
        return self.is_active and code in self.permission_codes

    def has_perm(self, perm, obj=None):
        return self.is_active and self.is_superuser

    def has_module_perms(self, app_label):
        return self.is_active and self.is_superuser

    @property
    def is_parish_admin(self):
        return self.is_superuser or bool(self.role_id and self.role.grants_all)

    def can_assign(self, role):
        if self.is_parish_admin:
            return True
        return not role.grants_all and role.codes <= self.permission_codes

    def can_manage(self, target):
        if self.is_superuser:
            return True
        if target.is_superuser:
            return False
        if not self.is_parish_admin and self.parish_id != target.parish_id:
            return False
        if target.pk != self.pk and target.dioceses.exists():
            return False
        if target.pk != self.pk and target.memberships.filter(is_active=True).exclude(parish_id=self.parish_id).exists():
            return False
        if target.role_id is None:
            return True
        return self.can_assign(target.role)

    @property
    def location_names(self):
        names = ["Main church"] if self.main_church_access else []
        return names + [s.name for s in self._stations()]

    @property
    def outstation_ids(self):
        return [s.pk for s in self._stations()]

    def _stations(self):
        if self.membership is None:
            return self.outstations.all()
        return self.membership.outstations.all() if self.membership else []


class ParishMembership(SyncModel):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="memberships")
    parish = models.ForeignKey(Parish, on_delete=models.CASCADE, related_name="memberships")
    role = models.ForeignKey(Role, null=True, blank=True, on_delete=models.PROTECT, related_name="memberships")
    outstations = models.ManyToManyField(Outstation, blank=True, related_name="memberships")
    main_church_access = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["parish__name"]
        constraints = [models.UniqueConstraint(fields=["user", "parish"], name="uniq_membership")]

    def __str__(self):
        return f"{self.user} at {self.parish}"


# User.parish, role and main_church_access mirror the membership in use.
@receiver(post_save, sender=User)
def mirror_to_membership(sender, instance, raw=False, update_fields=None, **kwargs):
    if raw or instance.is_superuser or not instance.parish_id:
        return
    if update_fields and not {"parish", "role", "main_church_access"} & set(update_fields):
        return
    membership, created = ParishMembership.objects.update_or_create(
        user=instance, parish_id=instance.parish_id,
        defaults={"role_id": instance.role_id, "main_church_access": instance.main_church_access},
    )
    if created:
        membership.outstations.set(instance.outstations.filter(parish_id=instance.parish_id))


@receiver(m2m_changed, sender=User.outstations.through)
def enforce_user_outstation_tenant(sender, instance, action, reverse, pk_set, **kwargs):
    if action != "pre_add" or not pk_set:
        return
    from django.core.exceptions import ValidationError
    if reverse:
        if User.objects.filter(pk__in=pk_set).exclude(parish_id=instance.parish_id).exists():
            raise ValidationError("A user can only be assigned outstations in their own parish.")
    else:
        stations = Outstation.objects.filter(pk__in=pk_set)
        if instance.parish_id is None or stations.exclude(parish_id=instance.parish_id).exists():
            raise ValidationError("A user can only be assigned outstations in their own parish.")


@receiver(m2m_changed, sender=ParishMembership.outstations.through)
def enforce_membership_outstation_tenant(sender, instance, action, reverse, pk_set, **kwargs):
    if action != "pre_add" or not pk_set:
        return
    from django.core.exceptions import ValidationError
    if reverse:
        if ParishMembership.objects.filter(pk__in=pk_set).exclude(parish_id=instance.parish_id).exists():
            raise ValidationError("An outstation can only be assigned to memberships in its own parish.")
    elif Outstation.objects.filter(pk__in=pk_set).exclude(parish_id=instance.parish_id).exists():
        raise ValidationError("A membership can only include outstations in its own parish.")


@receiver(m2m_changed, sender=User.outstations.through)
def mirror_outstations(sender, instance, action, reverse, **kwargs):
    if reverse or not action.startswith("post_"):
        return
    for membership in ParishMembership.objects.filter(user=instance, parish_id=instance.parish_id):
        membership.outstations.set(instance.outstations.filter(parish_id=instance.parish_id))


@receiver(post_save, sender=ParishMembership)
def mirror_to_user(sender, instance, **kwargs):
    user = User.objects.filter(pk=instance.user_id)
    user.filter(parish=None).update(parish=instance.parish_id)
    user.filter(parish=instance.parish_id).update(role=instance.role_id, main_church_access=instance.main_church_access)


@receiver(post_delete, sender=ParishMembership)
def clear_user(sender, instance, **kwargs):
    User.objects.filter(pk=instance.user_id, parish=instance.parish_id).update(parish=None, role=None)


def default_oversight_permissions():
    from .permissions import OVERSIGHT_CODES
    return sorted(OVERSIGHT_CODES)


class OrganizationMembership(SyncModel):
    """Read-only oversight membership at diocese or deanery level.

    Parish operations remain governed by ParishMembership. This model grants
    visibility over descendant parishes, never automatic write authority.
    """
    DIOCESE = "diocese"
    DEANERY = "deanery"
    SCOPE_CHOICES = [(DIOCESE, "Diocese"), (DEANERY, "Deanery")]

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="organization_memberships")
    scope_type = models.CharField(max_length=12, choices=SCOPE_CHOICES)
    diocese = models.ForeignKey(Diocese, null=True, blank=True, on_delete=models.CASCADE, related_name="memberships")
    deanery = models.ForeignKey(Deanery, null=True, blank=True, on_delete=models.CASCADE, related_name="memberships")
    permissions = models.JSONField(default=default_oversight_permissions, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["scope_type", "created_at"]
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(scope_type="diocese", diocese__isnull=False, deanery__isnull=True)
                    | models.Q(scope_type="deanery", diocese__isnull=True, deanery__isnull=False)
                ),
                name="org_membership_exactly_one_scope",
            ),
            models.UniqueConstraint(fields=["user", "diocese"], condition=models.Q(scope_type="diocese"), name="uniq_user_diocese_membership"),
            models.UniqueConstraint(fields=["user", "deanery"], condition=models.Q(scope_type="deanery"), name="uniq_user_deanery_membership"),
        ]

    def clean(self):
        from django.core.exceptions import ValidationError
        from .permissions import OVERSIGHT_CODES
        if self.scope_type == self.DIOCESE and (not self.diocese_id or self.deanery_id):
            raise ValidationError("A diocesan membership must reference exactly one diocese.")
        if self.scope_type == self.DEANERY and (not self.deanery_id or self.diocese_id):
            raise ValidationError("A deanery membership must reference exactly one deanery.")
        invalid = set(self.permissions or []) - set(OVERSIGHT_CODES)
        if invalid:
            raise ValidationError({"permissions": "Organisational memberships may grant read-only oversight permissions only."})

    def save(self, *args, **kwargs):
        # Model.clean protects admin/forms; repeat it here for scripts and jobs.
        self.clean()
        return super().save(*args, **kwargs)

    def covers_parish(self, parish):
        if not self.is_active:
            return False
        if self.scope_type == self.DIOCESE:
            return parish.diocese_id == self.diocese_id
        return parish.deanery_id == self.deanery_id

    def __str__(self):
        scope = self.diocese if self.scope_type == self.DIOCESE else self.deanery
        return f"{self.user} — {scope}"



class ActivityLog(SyncModel):
    ACTIONS = [
        ("created", "Created"),
        ("updated", "Updated"),
        ("deleted", "Deleted"),
        ("activated", "Activated"),
        ("deactivated", "Deactivated"),
        ("password_reset", "Password reset"),
        ("printed", "Printed"),
        ("login", "Signed in"),
    ]

    actor = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="activity")
    parish = models.ForeignKey(Parish, null=True, blank=True, on_delete=models.SET_NULL, related_name="activity")
    action = models.CharField(max_length=20, choices=ACTIONS)
    target_type = models.CharField(max_length=40, blank=True)
    target_label = models.CharField(max_length=160, blank=True)
    detail = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["parish", "-created_at"], name="activity_parish_created_idx"),
            models.Index(fields=["-created_at"], name="activity_created_idx"),
        ]

    def __str__(self):
        return f"{self.action} {self.target_type} {self.target_label}"
