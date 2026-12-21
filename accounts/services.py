import secrets

from django.db.models import Q

from .models import ActivityLog, ParishMembership, User

TEMP_ALPHABET = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKMNPQRSTUVWXYZ23456789"


def temp_password(length=10):
    return "".join(secrets.choice(TEMP_ALPHABET) for _ in range(length))


def record(actor, action, target_type, target_label, detail="", parish=None):
    if parish is None and getattr(actor, "pk", None) and not getattr(actor, "is_superuser", False):
        candidate = getattr(actor, "parish", None)
        if candidate and not ParishMembership.objects.filter(user=actor, parish=candidate, is_active=True).exists():
            candidate = None
        parish = candidate
    elif parish is None and getattr(actor, "is_superuser", False):
        parish = getattr(actor, "parish", None)
    ActivityLog.objects.create(
        actor=actor if getattr(actor, "pk", None) else None,
        parish=parish,
        action=action,
        target_type=target_type,
        target_label=target_label[:160],
        detail=detail[:255],
    )


def log_login(sender, request, user, **kwargs):
    # Login occurs before ActiveParishMiddleware can establish request context.
    # Set a narrow actor context so the user's own login audit row is allowed.
    from django.db import connection
    if connection.vendor == "postgresql":
        with connection.cursor() as cursor:
            cursor.execute("SELECT set_config('parish_hub.user_id', %s, false)", [str(user.pk)])
            cursor.execute("SELECT set_config('parish_hub.parish_id', %s, false)", [str(user.parish_id or "")])
    record(user, "login", "User", user.full_name)


def bind(user, membership):
    """Make one parish membership the user's active context for this request."""
    user.membership = membership or False
    user.parish = membership.parish if membership else None
    user.role = membership.role if membership else None
    user.main_church_access = bool(membership and membership.main_church_access)
    user.__dict__.pop("permission_codes", None)
    return user


def bind_all(users, parish):
    for user in users:
        match = next((m for m in user.memberships.all() if parish and m.parish_id == parish.pk), None)
        if match:
            bind(user, match)
    return users


def member_ids(parish, **filters):
    return ParishMembership.objects.filter(parish=parish, is_active=True, **filters).values("user_id")


def visible_users(actor):
    qs = User.objects.select_related("role", "parish").prefetch_related(
        "outstations", "memberships__role", "memberships__parish", "memberships__outstations"
    )
    if actor.is_superuser:
        return qs.filter(Q(pk__in=member_ids(actor.parish)) | Q(is_superuser=True)) if actor.parish_id else qs
    return qs.filter(pk__in=member_ids(actor.parish), is_superuser=False)


def other_active_admins(user):
    return (
        ParishMembership.objects.filter(parish=user.parish, is_active=True, user__is_active=True, role__grants_all=True)
        .exclude(user=user)
        .exists()
    )


def is_last_admin(user):
    if user.is_superuser or not (user.is_active and user.role_id and user.role.grants_all):
        return False
    return not other_active_admins(user)


def current_parish(user):
    from core.models import Parish

    if user.parish_id:
        return user.parish
    if user.is_superuser:
        return Parish.objects.filter(is_active=True).first()
    return None
