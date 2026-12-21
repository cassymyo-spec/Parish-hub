from django.http import HttpResponse
from django.shortcuts import redirect
from django.urls import reverse

from core.models import Parish

from .permissions import OVERSIGHT_CODES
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
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = request.user
        if user.is_authenticated:
            memberships = list(
                user.memberships.filter(is_active=True, parish__is_active=True)
                .select_related("parish", "role").prefetch_related("outstations")
            )
            wanted = request.session.get("parish_id")
            choices = list(Parish.objects.filter(is_active=True)) if user.is_superuser else [m.parish for m in memberships]
            overseen = []
            if not user.is_superuser:
                own = {p.pk for p in choices}
                overseen = list(Parish.objects.filter(is_active=True, diocese__overseers=user).exclude(pk__in=own))
                choices += overseen
            parish = (
                next((p for p in choices if str(p.pk) == wanted), None)
                or next((p for p in choices if p.pk == user.parish_id), None)
                or next(iter(choices), None)
            )
            match = next((m for m in memberships if parish and m.parish_id == parish.pk), None)
            bind(user, match)
            if user.is_superuser:
                user.parish = parish
                user.membership = match
            if parish in overseen:
                user.parish = parish
                user.oversight = True
                user.permission_codes = set(OVERSIGHT_CODES)
            user.parish_choices = choices
        return self.get_response(request)
