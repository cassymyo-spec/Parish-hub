import json
import calendar
from datetime import date, timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.mail import EmailMessage
from django.db.models import Count, Q
from django.db.models.functions import TruncMonth
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.templatetags.static import static
from django.utils import timezone
from django.views.decorators.cache import never_cache

from accounts.models import ActivityLog, User
from accounts.permissions import forbidden, is_htmx, require, toast_header
from accounts.services import current_parish, record, visible_users

from .forms import EmailSettingsForm, OutstationForm, ParishForm
from .models import EmailSettings, Outstation, Parish


def permission_denied(request, exception=None):
    return render(request, "403.html", status=403)


@login_required
def dashboard(request):
    user = request.user
    ctx = {}
    if user.can("users.view"):
        ctx["stats"] = visible_users(user).aggregate(
            total=Count("pk"),
            clergy=Count("pk", filter=Q(is_clergy=True)),
            lay=Count("pk", filter=Q(is_clergy=False)),
            inactive=Count("pk", filter=Q(is_active=False)),
        )
    parish = current_parish(user)
    if parish and user.can("congregants.view"):
        from people.models import Family, Congregant
        from people.views import congregant_qs
        from sacraments.models import Baptism

        people = congregant_qs(user, parish)
        ctx["people_stats"] = {
            "congregants": people.count(),
            "families": Family.objects.filter(parish=parish).count(),
            "baptisms": Baptism.objects.filter(parish=parish, date__year=timezone.localdate().year).count(),
        }

        # Demographics are calculated from the same permission-scoped queryset
        # used for the parish register; no sample or fabricated figures.
        demographic_total = people.count()
        gender_counts = people.aggregate(
            male=Count("pk", filter=Q(gender="M")),
            female=Count("pk", filter=Q(gender="F")),
        )
        gender_counts["unspecified"] = max(0, demographic_total - gender_counts["male"] - gender_counts["female"])
        ctx["demographic_total"] = demographic_total
        ctx["gender_demographics"] = [
            {"label": "Women", "value": gender_counts["female"], "key": "female", "percent": round(gender_counts["female"] * 100 / demographic_total) if demographic_total else 0},
            {"label": "Men", "value": gender_counts["male"], "key": "male", "percent": round(gender_counts["male"] * 100 / demographic_total) if demographic_total else 0},
            {"label": "Not specified", "value": gender_counts["unspecified"], "key": "unspecified", "percent": round(gender_counts["unspecified"] * 100 / demographic_total) if demographic_total else 0},
        ]

        today = timezone.localdate()
        def years_ago(years):
            try:
                return today.replace(year=today.year - years)
            except ValueError:  # 29 February in a non-leap year
                return today.replace(year=today.year - years, day=28)

        age_13, age_18, age_36, age_60 = (years_ago(n) for n in (13, 18, 36, 60))
        age_bands = [
            ("0–12", Q(date_of_birth__gt=age_13)),
            ("13–17", Q(date_of_birth__lte=age_13, date_of_birth__gt=age_18)),
            ("18–35", Q(date_of_birth__lte=age_18, date_of_birth__gt=age_36)),
            ("36–59", Q(date_of_birth__lte=age_36, date_of_birth__gt=age_60)),
            ("60+", Q(date_of_birth__lte=age_60)),
        ]
        age_demographics = []
        for label, condition in age_bands:
            value = people.filter(date_of_birth__isnull=False).filter(condition).count()
            age_demographics.append({"label": label, "value": value, "percent": round(value * 100 / demographic_total) if demographic_total else 0})
        age_known = sum(item["value"] for item in age_demographics)
        age_demographics.append({"label": "Not recorded", "value": max(0, demographic_total - age_known), "percent": round(max(0, demographic_total - age_known) * 100 / demographic_total) if demographic_total else 0})
        ctx["age_demographics"] = age_demographics
        ctx["age_demographic_max"] = max([item["value"] for item in age_demographics] or [0]) or 1

        # Monthly registrations are derived from actual congregant creation dates.
        today = timezone.localdate()
        first_month = today.replace(day=1)
        months = []
        cursor = first_month
        for _ in range(6):
            months.append(cursor)
            cursor = (cursor - timedelta(days=1)).replace(day=1)
        months.reverse()
        start = months[0]
        registrations = (
            Congregant.objects.filter(parish=parish, created_at__date__gte=start)
            .annotate(month=TruncMonth("created_at"))
            .values("month").annotate(total=Count("pk")).order_by("month")
        )
        by_month = {row["month"].date().replace(day=1): row["total"] for row in registrations if row["month"]}
        ctx["growth_months"] = [
            {"label": calendar.month_abbr[m.month], "value": by_month.get(m, 0)} for m in months
        ]
        ctx["growth_max"] = max([x["value"] for x in ctx["growth_months"]] or [0]) or 1
    ctx["outstation_count"] = parish.outstations.filter(is_active=True).count() if parish else 0
    if user.can("logs.view"):
        logs = ActivityLog.objects.select_related("actor")
        if not user.is_superuser:
            logs = logs.filter(parish=user.parish)
        ctx["recent"] = logs[:6]
    return render(request, "dashboard.html", ctx)


def offline(request):
    return render(request, "offline.html")


@never_cache
def service_worker(request):
    body = render(request, "sw.js", {"precache": [static("css/app.css"), static("js/app.js"), static("js/htmx.min.js"), static("img/icon.svg"), static("img/graphite.png")]}).content
    return HttpResponse(body, content_type="application/javascript", headers={"Service-Worker-Allowed": "/"})


def manifest(request):
    data = {
        "name": "Parish Hub",
        "short_name": "Parish Hub",
        "start_url": "/",
        "scope": "/",
        "display": "standalone",
        "background_color": "#ffffff",
        "theme_color": "#1a56db",
        "icons": [
            {"src": static("img/icon-192.png"), "sizes": "192x192", "type": "image/png"},
            {"src": static("img/icon-512.png"), "sizes": "512x512", "type": "image/png"},
        ],
    }
    return HttpResponse(json.dumps(data), content_type="application/manifest+json")


def parish_for(request):
    return current_parish(request.user)


@require("parish.view")
def parish_detail(request):
    parish = parish_for(request)
    stations = []
    if parish:
        stations = parish.outstations.annotate(user_count=Count("users")).order_by("name")
    return render(request, "parish/detail.html", {"parish": parish, "stations": stations})


@require("parish.edit")
def parish_edit(request):
    parish = parish_for(request)
    if parish is None and not request.user.is_superuser:
        return forbidden(request)
    form = ParishForm(request.POST or None, instance=parish)
    if request.method == "POST" and form.is_valid():
        saved = form.save()
        if request.user.is_superuser and request.user.parish_id is None:
            request.user.parish = saved
            request.user.save(update_fields=["parish"])
        record(request.user, "updated" if parish else "created", "Parish", saved.name, parish=saved)
        return HttpResponse(
            status=204,
            headers={"HX-Trigger": toast_header("Parish saved.", closeModal={}, refreshParish={})},
        )
    title = "Edit parish" if parish else "Create parish"
    return render(request, "parish/_parish_form.html", {"form": form, "title": title})


@require("parish.create")
def outstation_create(request):
    parish = parish_for(request)
    if parish is None:
        return forbidden(request)
    form = OutstationForm(request.POST or None, parish=parish, initial={"is_active": True})
    if request.method == "POST" and form.is_valid():
        station = form.save()
        record(request.user, "created", "Outstation", station.name, parish=parish)
        return HttpResponse(
            status=204,
            headers={"HX-Trigger": toast_header(f"{station.name} added.", closeModal={}, refreshParish={})},
        )
    return render(request, "parish/_station_form.html", {"form": form, "title": "Add outstation", "action": request.path})


@require("parish.edit")
def outstation_edit(request, pk):
    parish = parish_for(request)
    station = get_object_or_404(Outstation, pk=pk, parish=parish)
    form = OutstationForm(request.POST or None, instance=station, parish=parish)
    if request.method == "POST" and form.is_valid():
        station = form.save()
        record(request.user, "updated", "Outstation", station.name, parish=parish)
        return HttpResponse(
            status=204,
            headers={"HX-Trigger": toast_header(f"{station.name} updated.", closeModal={}, refreshParish={})},
        )
    return render(request, "parish/_station_form.html", {"form": form, "title": "Edit outstation", "action": request.path})


@require("parish.delete")
def outstation_delete(request, pk):
    parish = parish_for(request)
    station = get_object_or_404(Outstation.objects.annotate(user_count=Count("users")), pk=pk, parish=parish)
    if request.method == "POST":
        if station.user_count:
            return HttpResponse(
                status=204,
                headers={"HX-Trigger": toast_header(f"{station.user_count} user(s) are assigned here. Deactivate it instead.", "error")},
            )
        name = station.name
        record(request.user, "deleted", "Outstation", name, parish=parish)
        station.delete()
        return HttpResponse(
            status=204,
            headers={"HX-Trigger": toast_header(f"{name} deleted.", closeModal={}, refreshParish={})},
        )
    return render(request, "parish/_station_delete.html", {"station": station})


@require("settings.view")
def settings_page(request):
    return render(request, "settings/index.html", {"conf": EmailSettings.load(), "can_edit": request.user.can("settings.edit")})


@require("settings.edit")
def settings_email_edit(request):
    conf = EmailSettings.load()
    form = EmailSettingsForm(request.POST or None, instance=conf)
    if request.method == "POST" and form.is_valid():
        form.save()
        record(request.user, "updated", "Settings", "Email settings")
        if is_htmx(request):
            return HttpResponse(
                status=204,
                headers={"HX-Trigger": toast_header("Email settings saved.", refreshSettings={}, closeModal={})},
            )
        messages.success(request, "Email settings saved.")
        return redirect("core:settings")
    return render(request, "settings/_email_form.html", {"form": form, "conf": conf})


@require("settings.edit")
def settings_test_email(request):
    if request.method != "POST":
        return forbidden(request)
    conf = EmailSettings.load()
    if not conf.is_configured:
        return HttpResponse(status=204, headers={"HX-Trigger": toast_header("Save the mail server and sender email first.", "error")})
    try:
        sent = EmailMessage(
            "Parish Hub test email",
            "This is a test email from Parish Hub. Your email settings work.",
            to=[request.user.email],
        ).send()
    except Exception as exc:
        detail = str(exc).strip().splitlines()[0][:140] if str(exc).strip() else exc.__class__.__name__
        return HttpResponse(status=204, headers={"HX-Trigger": toast_header(f"Test failed: {detail}", "error")})
    message = f"Test email sent to {request.user.email}." if sent else "The server accepted no message."
    return HttpResponse(status=204, headers={"HX-Trigger": toast_header(message, "success" if sent else "error")})
