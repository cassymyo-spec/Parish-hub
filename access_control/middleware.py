"""PostgreSQL RLS context established before tenant-aware middleware."""
import uuid

from django.contrib.auth import SESSION_KEY
from django.db import connection, transaction


class RLSContextMiddleware:
    """Bind database visibility to the authenticated user for this request.

    This middleware must run immediately after AuthenticationMiddleware and
    before ActiveParishMiddleware. The membership policy permits a user to
    read their own membership rows while this middleware discovers all granted
    parish IDs; all other tenant tables remain closed until that list is set.
    PostgreSQL transaction-local settings are automatically cleared at the end
    of the request transaction, including when the request raises an exception.
    """
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if connection.vendor != "postgresql":
            return self.get_response(request)

        # AuthenticationMiddleware exposes a lazy user. Seed the session user
        # ID before resolving it so the accounts_user RLS policy permits the
        # authentication lookup itself without opening other user rows.
        session_user_id = request.session.get(SESSION_KEY, "")
        try:
            user_id = str(uuid.UUID(str(session_user_id))) if session_user_id else ""
        except (TypeError, ValueError, AttributeError):
            user_id = ""

        with transaction.atomic():
            setting_names = (
                "parish_hub.user_id", "parish_hub.is_platform_admin", "parish_hub.parish_id",
                "parish_hub.parish_ids", "parish_hub.can_write",
            )
            with connection.cursor() as cursor:
                previous = {}
                for name in setting_names:
                    cursor.execute("SELECT current_setting(%s, true)", [name])
                    previous[name] = cursor.fetchone()[0] or ""
                cursor.execute("SELECT set_config('parish_hub.user_id', %s, true)", [user_id])
                cursor.execute("SELECT set_config('parish_hub.is_platform_admin', '0', true)")
                cursor.execute("SELECT set_config('parish_hub.parish_id', '', true)")
                cursor.execute("SELECT set_config('parish_hub.parish_ids', '', true)")
                cursor.execute("SELECT set_config('parish_hub.can_write', '0', true)")

            try:
                user = getattr(request, "user", None)
                authenticated = bool(user and user.is_authenticated)
                platform_admin = bool(authenticated and user.is_superuser)
                if platform_admin:
                    with connection.cursor() as cursor:
                        cursor.execute("SELECT set_config('parish_hub.is_platform_admin', '1', true)")
                parish_ids = []
                if authenticated and user.is_active and not platform_admin:
                    from .policies import accessible_parishes
                    parish_ids = [str(value) for value in accessible_parishes(user).values_list("pk", flat=True)]

                with connection.cursor() as cursor:
                    cursor.execute("SELECT set_config('parish_hub.parish_ids', %s, true)", [",".join(parish_ids)])
                    selected = str(getattr(user, "parish_id", "") or "") if authenticated else ""
                    cursor.execute("SELECT set_config('parish_hub.parish_id', %s, true)", [selected if selected in parish_ids else ""])

                return self.get_response(request)
            finally:
                # TestCase wraps requests in an outer transaction, so explicitly
                # restore the prior local values as well as relying on rollback.
                if not connection.needs_rollback:
                    with connection.cursor() as cursor:
                        for name, value in previous.items():
                            cursor.execute("SELECT set_config(%s, %s, true)", [name, value])
