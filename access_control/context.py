"""Explicit tenant context for management commands and background jobs."""
from contextlib import contextmanager
from django.db import connection, transaction


@contextmanager
def tenant_context(*, parish_id=None, user_id=None, platform_admin=False):
    """Run trusted non-request work under an explicit RLS tenant context."""
    if connection.vendor != "postgresql":
        yield
        return
    with transaction.atomic():
        with connection.cursor() as cursor:
            cursor.execute("SELECT set_config('parish_hub.parish_id', %s, false)", [str(parish_id or "")])
            cursor.execute("SELECT set_config('parish_hub.user_id', %s, false)", [str(user_id or "")])
            cursor.execute("SELECT set_config('parish_hub.parish_ids', %s, false)", [str(parish_id or "")])
            cursor.execute("SELECT set_config('parish_hub.is_platform_admin', %s, false)", ["1" if platform_admin else "0"])
            cursor.execute("SELECT set_config('parish_hub.can_write', %s, false)", ["1" if (parish_id or platform_admin) else "0"])
        try:
            yield
        finally:
            with connection.cursor() as cursor:
                cursor.execute("SELECT set_config('parish_hub.parish_id', '', false)")
                cursor.execute("SELECT set_config('parish_hub.user_id', '', false)")
                cursor.execute("SELECT set_config('parish_hub.parish_ids', '', false)")
                cursor.execute("SELECT set_config('parish_hub.is_platform_admin', '0', false)")
                cursor.execute("SELECT set_config('parish_hub.can_write', '0', false)")


def activate_request_context(user, request=None):
    """Refresh transaction-local RLS context after an in-request login/reset.

    Authentication happens after middleware has processed an anonymous
    request. Call this before login signals or audit writes so those operations
    receive the newly authenticated user's exact parish scope.
    """
    if connection.vendor != "postgresql":
        return
    from .policies import accessible_parishes
    from accounts.models import ParishMembership

    user_id = str(user.pk)
    platform_admin = bool(user.is_superuser)
    with connection.cursor() as cursor:
        cursor.execute("SELECT set_config('parish_hub.user_id', %s, true)", [user_id])
        cursor.execute("SELECT set_config('parish_hub.is_platform_admin', %s, true)", ["1" if platform_admin else "0"])
        cursor.execute("SELECT set_config('parish_hub.parish_ids', '', true)")
        cursor.execute("SELECT set_config('parish_hub.parish_id', '', true)")
        cursor.execute("SELECT set_config('parish_hub.can_write', '0', true)")

    choices = list(accessible_parishes(user).values_list("pk", flat=True))
    wanted = request.session.get("parish_id") if request is not None else None
    selected = next((pk for pk in choices if str(pk) == str(wanted)), None)
    if selected is None and user.parish_id in choices:
        selected = user.parish_id
    if selected is None and choices:
        selected = choices[0]
    can_write = platform_admin or bool(selected and ParishMembership.objects.filter(user=user, parish_id=selected, is_active=True).exists())
    with connection.cursor() as cursor:
        cursor.execute("SELECT set_config('parish_hub.parish_ids', %s, true)", [",".join(str(pk) for pk in choices)])
        cursor.execute("SELECT set_config('parish_hub.parish_id', %s, true)", [str(selected or "")])
        cursor.execute("SELECT set_config('parish_hub.can_write', %s, true)", ["1" if can_write else "0"])
    # A related parish may have been cached as unavailable by an anonymous
    # login query before the tenant context was activated.
    user._state.fields_cache.pop("parish", None)
