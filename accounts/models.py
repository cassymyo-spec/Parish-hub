import uuid

from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.db import models
from django.utils import timezone
from django.utils.functional import cached_property

from core.models import Outstation, Parish, SyncModel

from .permissions import ALL_CODES


class Role(SyncModel):
    name = models.CharField(max_length=60, unique=True)
    description = models.CharField(max_length=200, blank=True)
    permissions = models.JSONField(default=list, blank=True)
    grants_all = models.BooleanField(default=False)
    is_system = models.BooleanField(default=False)

    class Meta:
        ordering = ["-grants_all", "name"]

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

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["first_name", "last_name"]

    class Meta:
        ordering = ["last_name", "first_name"]

    def __str__(self):
        return self.full_name

    def save(self, *args, **kwargs):
        self.email = self.email.lower()
        self.is_clergy = self.user_type == "clergy"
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
        if target.role_id is None:
            return True
        return self.can_assign(target.role)

    @property
    def location_names(self):
        names = ["Main church"] if self.main_church_access else []
        return names + [s.name for s in self.outstations.all()]

    @property
    def outstation_ids(self):
        return list(self.outstations.values_list("pk", flat=True))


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
