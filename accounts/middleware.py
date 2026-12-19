from django.http import HttpResponse
from django.shortcuts import redirect
from django.urls import reverse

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
