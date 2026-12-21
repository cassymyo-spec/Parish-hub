from django.http import HttpResponse
from django.shortcuts import redirect
from django.urls import reverse
from django.db import connection

from access_control.policies import accessible_parishes, oversight_permissions_for
from .services import bind

EXEMPT_PREFIXES = ("/static/",)
EXEMPT_PATHS = ("/sw.js", "/offline/", "/manifest.webmanifest")


class ForcePasswordChangeMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated and user.must_change_password:
            path = request.path
            allowed = (
                path.startswith(reverse("accounts:password_change"))
                or path == reverse("accounts:logout")
                or path in EXEMPT_PATHS
                or path.startswith(EXEMPT_PREFIXES)
            )
            if not allowed:
                target = reverse("accounts:password_change")
                if request.headers.get("HX-Request") == "true":
                    return HttpResponse(status=204, headers={"HX-Redirect": target})
                return redirect(target)
        return self.get_response(request)


class ActiveParishMiddleware:
    """Resolve the user's active parish from explicit, hierarchy-aware grants."""
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = request.user
        if user.is_authenticated:
            memberships = list(
                user.memberships.filter(is_active=True, parish__is_active=True)
                .select_related("parish", "role").prefetch_related("outstations")
            )
            choices = list(accessible_parishes(user).select_related("diocese", "deanery"))
            wanted = request.session.get("parish_id")
            parish = (
                next((p for p in choices if str(p.pk) == str(wanted)), None)
                or next((p for p in choices if p.pk == user.parish_id), None)
                or next(iter(choices), None)
            )
            match = next((m for m in memberships if parish and m.parish_id == parish.pk), None)
            bind(user, match)
            user.parish_choices = choices
            user.oversight = False
            if user.is_superuser:
                user.parish = parish
                user.membership = match
            elif parish and match is None:
                # Diocese/deanery members and legacy diocesan overseers are
                # read-only, even if their underlying role has write codes.
                user.parish = parish
                user.oversight = True
                user.permission_codes = oversight_permissions_for(user, parish)
            if connection.vendor == "postgresql":
                with connection.cursor() as cursor:
                    selected_id = str(parish.pk) if parish else ""
                    can_write = bool(user.is_superuser or match is not None)
                    cursor.execute("SELECT set_config('parish_hub.parish_id', %s, true)", [selected_id])
                    cursor.execute("SELECT set_config('parish_hub.can_write', %s, true)", ["1" if can_write else "0"])
        return self.get_response(request)
