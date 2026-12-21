from django.contrib.auth.decorators import login_required
from django.shortcuts import render

from accounts.permissions import forbidden
from access_control.policies import has_permission
from .services.overview import build_overview
from .services.financial_intelligence import build_financial_intelligence


@login_required
def dashboard(request):
    # Institutional Intelligence is a read-only reporting surface.
    if not has_permission(request.user, "reports.view"):
        return forbidden(request)
    context = build_overview(request.user, request.GET)
    # Finance is a separately permissioned data domain. Do not query or expose
    # it merely because a user can view general institutional reports.
    if has_permission(request.user, "finance.view"):
        context["financial_intelligence"] = build_financial_intelligence(
            context["parishes"], context["filters"]["start"], context["filters"]["end"]
        )
    else:
        context["financial_intelligence"] = {"available": False}
    return render(request, "institutional_intelligence/dashboard.html", context)
