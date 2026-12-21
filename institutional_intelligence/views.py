from django.contrib.auth.decorators import login_required
from django.shortcuts import render

from accounts.permissions import forbidden
from access_control.policies import has_permission
from .services.overview import build_overview


@login_required
def dashboard(request):
    # Institutional Intelligence is a read-only reporting surface.
    if not has_permission(request.user, "reports.view"):
        return forbidden(request)
    context = build_overview(request.user, request.GET)
    return render(request, "institutional_intelligence/dashboard.html", context)
