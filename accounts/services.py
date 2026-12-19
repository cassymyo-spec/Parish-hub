import secrets

from .models import ActivityLog, User

TEMP_ALPHABET = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKMNPQRSTUVWXYZ23456789"


def temp_password(length=10):
    return "".join(secrets.choice(TEMP_ALPHABET) for _ in range(length))


def record(actor, action, target_type, target_label, detail="", parish=None):
    ActivityLog.objects.create(
        actor=actor if getattr(actor, "pk", None) else None,
        parish=parish or getattr(actor, "parish", None),
        action=action,
        target_type=target_type,
        target_label=target_label[:160],
        detail=detail[:255],
    )


def log_login(sender, request, user, **kwargs):
    record(user, "login", "User", user.full_name)


def visible_users(actor):
    qs = User.objects.select_related("role", "parish").prefetch_related("outstations")
    if actor.is_superuser:
        return qs
    return qs.filter(parish=actor.parish, is_superuser=False)


def other_active_admins(user):
    return (
        User.objects.filter(parish=user.parish, is_active=True, role__grants_all=True)
        .exclude(pk=user.pk)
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
