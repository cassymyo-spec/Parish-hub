import json
import calendar
from functools import wraps
from datetime import date, timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.mail import EmailMessage
from django.db import transaction
from django.db.models import Count, Q, Sum
from django.db.models.functions import TruncMonth
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.templatetags.static import static
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache

from accounts.models import ActivityLog, ParishMembership, User
from accounts.permissions import forbidden, is_htmx, require, toast_header
from accounts.services import current_parish, record, temp_password, visible_users
from accounts.views import parse_uuid

from .forms import DeaneryForm, EmailSettingsForm, MemberForm, NewParishForm, OutstationForm, OverseerForm, ParishForm
from .models import Deanery, Diocese, EmailSettings, Outstation, Parish


def permission_denied(request, exception=None):
    return render(request, "403.html", status=403)


@login_required
def dashboard(request):
    user = request.user
    from access_control.policies import has_permission
    ctx = {}
    if has_permission(user, "users.view"):
        ctx["stats"] = visible_users(user).aggregate(
            total=Count("pk"),
            clergy=Count("pk", filter=Q(user_type="clergy")),
            council=Count("pk", filter=Q(user_type="parish_council")),
            staff=Count("pk", filter=Q(user_type="staff")),
            inactive=Count("pk", filter=Q(is_active=False)),
        )
    parish = current_parish(user)
    if parish and has_permission(user, "congregants.view"):
        from people.models import Family, Congregant
        from sacraments.models import Baptism

        from core.crud import scope_outstation

        # One query for every headline number and demographic band
        # (it used to be a separate COUNT per band).
        people = scope_outstation(Congregant.objects.filter(parish=parish), user)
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
        agg = people.aggregate(
            total=Count("pk"),
            male=Count("pk", filter=Q(gender="M")),
            female=Count("pk", filter=Q(gender="F")),
            **{f"band{i}": Count("pk", filter=cond) for i, (_, cond) in enumerate(age_bands)},
        )
        demographic_total = agg["total"]
        ctx["people_stats"] = {
            "congregants": demographic_total,
            "families": Family.objects.filter(parish=parish).count(),
            "baptisms": Baptism.objects.filter(parish=parish, date__year=today.year).count(),
        }

        def pct(value):
            return round(value * 100 / demographic_total) if demographic_total else 0

        unspecified = max(0, demographic_total - agg["male"] - agg["female"])
        ctx["demographic_total"] = demographic_total
        ctx["gender_demographics"] = [
            {"label": "Women", "value": agg["female"], "key": "female", "percent": pct(agg["female"])},
            {"label": "Men", "value": agg["male"], "key": "male", "percent": pct(agg["male"])},
            {"label": "Not specified", "value": unspecified, "key": "unspecified", "percent": pct(unspecified)},
        ]
        age_demographics = [
            {"label": label, "value": agg[f"band{i}"], "percent": pct(agg[f"band{i}"])}
            for i, (label, _) in enumerate(age_bands)
        ]
        age_known = sum(item["value"] for item in age_demographics)
        missing = max(0, demographic_total - age_known)
        age_demographics.append({"label": "Not recorded", "value": missing, "percent": pct(missing)})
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
    if has_permission(user, "logs.view"):
        logs = ActivityLog.objects.select_related("actor")
        if user.parish_id or not user.is_superuser:
            logs = logs.filter(parish=user.parish)
        ctx["recent"] = logs[:6]
    return render(request, "dashboard.html", ctx)


def offline(request):
    return render(request, "offline.html")


@never_cache
def service_worker(request):
    body = render(request, "sw.js", {"precache": [static("css/app.css"), static("js/app.js"), static("js/sweetalert2.all.min.js"), static("js/htmx.min.js"), static("img/icon.svg"), static("img/graphite.png")]}).content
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
        stations = parish.outstations.annotate(user_count=Count("memberships")).order_by("name")
    return render(request, "parish/detail.html", {"parish": parish, "stations": stations})


@require("parish.edit")
def parish_edit(request):
    parish = parish_for(request)
    if parish is None:
        return redirect("core:parishes") if request.user.is_superuser else forbidden(request)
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
    station = get_object_or_404(Outstation.objects.annotate(user_count=Count("memberships")), pk=pk, parish=parish)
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
    from access_control.policies import has_permission
    from governance.forms import GovernanceSettingsForm
    from governance.models import GovernanceSettings
    governance_settings = GovernanceSettings.load()
    return render(request, "settings/index.html", {
        "conf": EmailSettings.load(),
        "can_edit": has_permission(request.user, "settings.edit"),
        "governance_settings": governance_settings,
        "governance_form": GovernanceSettingsForm(instance=governance_settings),
    })


@require("settings.edit")
def settings_governance_edit(request):
    from governance.forms import GovernanceSettingsForm
    from governance.models import GovernanceSettings
    if request.method != "POST":
        return forbidden(request)
    settings_obj = GovernanceSettings.load()
    form = GovernanceSettingsForm(request.POST, instance=settings_obj)
    if form.is_valid():
        form.save()
        record(request.user, "updated", "Settings", "Leadership tenure policy")
        messages.success(request, "Leadership tenure settings saved.")
    else:
        messages.error(request, "Please enter a valid tenure between 1 and 12 years.")
    return redirect("core:settings")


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


@login_required
def diocese(request):
    from finance.models import FinanceTransaction
    from access_control.policies import accessible_parishes, permission_codes_for

    if not request.user.is_superuser and not request.user.dioceses.exists() and not request.user.organization_memberships.filter(is_active=True).exists():
        return forbidden(request)
    year = timezone.localdate().year
    rows = []
    for parish in accessible_parishes(request.user).select_related("diocese", "deanery"):
        codes = permission_codes_for(request.user, parish)
        can_people = "congregants.view" in codes
        can_sacraments = "sacraments.view" in codes
        can_finance = "finance.view" in codes
        money = {"income": None, "expense": None}
        if can_finance:
            money = FinanceTransaction.objects.filter(parish=parish, account__guild__isnull=True, status="posted", date__year=year).aggregate(
                income=Sum("amount", filter=Q(kind="income")), expense=Sum("amount", filter=Q(kind="expense"))
            )
        rows.append({
            "parish": parish,
            "congregants": parish.congregants.filter(status="active").count() if can_people else None,
            "baptisms": parish.baptisms.filter(date__year=year).count() if can_sacraments else None,
            "confirmations": parish.confirmations.filter(date__year=year).count() if can_sacraments else None,
            "marriages": parish.marriages.filter(date__year=year).count() if can_sacraments else None,
            "income": money["income"],
            "expense": money["expense"],
            "can_finance": can_finance,
        })
    return render(request, "diocese.html", {"rows": rows, "year": year})


def new_account(data):
    password = temp_password()
    user = User.objects.create_user(
        data["email"], password, first_name=data["first_name"], last_name=data["last_name"], must_change_password=True
    )
    return user, password


def superuser_only(view):
    @login_required
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        return view(request, *args, **kwargs) if request.user.is_superuser else forbidden(request)

    return wrapped


def parish_cards():
    return Parish.objects.select_related("diocese", "deanery").annotate(
        member_total=Count("memberships", distinct=True),
        station_total=Count("outstations", distinct=True),
        people_total=Count("congregants", distinct=True),
    )


def go(request, url, message):
    messages.success(request, message)
    return HttpResponse(status=204, headers={"HX-Redirect": url}) if is_htmx(request) else redirect(url)


def modal(request, form, title, button, done=None):
    return render(request, "platform/_form.html", {"form": form, "title": title, "button": button, "done": done})


@superuser_only
def start(request):
    parishes = list(parish_cards().filter(is_active=True).order_by("name"))
    totals = {
        "parishes": len(parishes),
        "congregants": sum(p.people_total for p in parishes),
        "outstations": sum(p.station_total for p in parishes),
        "members": sum(p.member_total for p in parishes),
    }
    return render(request, "platform/start.html", {"parishes": parishes, "totals": totals, "today": timezone.localdate()})


@superuser_only
def parishes(request):
    return render(request, "platform/parishes.html", {
        "parishes": parish_cards(), "tab": "parishes",
        "deanery_count": Deanery.objects.count(),
    })


@superuser_only
def deaneries(request):
    rows = Deanery.objects.select_related("diocese").annotate(
        parish_total=Count("parishes", distinct=True),
        outstation_total=Count("parishes__outstations", distinct=True),
    )
    return render(request, "platform/deaneries.html", {"deaneries": rows, "tab": "deaneries"})


@superuser_only
def deanery_detail(request, pk):
    deanery = get_object_or_404(Deanery.objects.select_related("diocese"), pk=pk)
    parishes = parish_cards().filter(deanery=deanery)
    return render(request, "platform/deanery.html", {"deanery": deanery, "parishes": parishes})


@superuser_only
def deanery_new(request):
    form = DeaneryForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        deanery = form.save()
        record(request.user, "created", "Deanery", deanery.name, deanery.diocese.name)
        return go(request, reverse("core:deaneries"), f"{deanery.name} created.")
    return modal(request, form, "Add deanery", "Add deanery")


@superuser_only
def deanery_change(request, pk):
    deanery = get_object_or_404(Deanery, pk=pk)
    form = DeaneryForm(request.POST or None, instance=deanery)
    if request.method == "POST" and form.is_valid():
        deanery = form.save()
        record(request.user, "updated", "Deanery", deanery.name, deanery.diocese.name)
        return go(request, reverse("core:deaneries"), f"{deanery.name} saved.")
    return modal(request, form, "Edit deanery", "Save deanery")


def save_parish(request, form, parish):
    deanery = form.cleaned_data["deanery"]
    parish.name = form.cleaned_data["name"]
    parish.deanery = deanery
    parish.diocese = deanery.diocese
    parish.save()
    record(request.user, "updated", "Parish", parish.name, parish=parish)
    return go(request, reverse("core:parish_manage", args=[parish.pk]), f"{parish.name} saved.")


@superuser_only
def parish_new(request):
    form = NewParishForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        return save_parish(request, form, Parish())
    return modal(request, form, "Add parish", "Add parish")


@superuser_only
def parish_change(request, pk):
    parish = get_object_or_404(Parish, pk=pk)
    initial = {"name": parish.name, "deanery": parish.deanery_id}
    form = NewParishForm(request.POST or None, initial=initial, instance=parish)
    if request.method == "POST" and form.is_valid():
        return save_parish(request, form, parish)
    return modal(request, form, "Edit parish", "Save parish")


@superuser_only
def parish_manage(request, pk):
    parish = get_object_or_404(parish_cards(), pk=pk)
    members = parish.memberships.select_related("user", "role").order_by("user__first_name")
    return render(request, "platform/parish.html", {"parish": parish, "members": members})


@superuser_only
def member_add(request, pk):
    parish = get_object_or_404(Parish, pk=pk)
    form = MemberForm(request.POST or None, parish=parish)
    url = reverse("core:parish_manage", args=[parish.pk])
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        with transaction.atomic():
            user, password = data["user"], None
            if user is None:
                user, password = new_account(data)
            ParishMembership.objects.update_or_create(
                user=user, parish=parish, defaults={"role": data["role"], "is_active": True}
            )
        record(request.user, "created", "Member", user.full_name, parish=parish)
        if password:
            return render(request, "platform/_password.html", {"person": user, "password": password, "url": url})
        return go(request, url, f"{user.full_name} added.")
    return modal(request, form, f"Add member to {parish.name}", "Add member")


def confirm(request, title, text):
    return render(request, "platform/_confirm.html", {"title": title, "text": text, "action": request.get_full_path()})


@superuser_only
def parishmember_remove(request, pk):
    membership = get_object_or_404(ParishMembership.objects.select_related("user", "parish"), pk=pk)
    name, parish = membership.user.full_name, membership.parish
    if request.method == "POST":
        record(request.user, "deleted", "Member", name, parish=parish)
        membership.delete()
        return go(request, reverse("core:parish_manage", args=[parish.pk]), f"{name} removed.")
    return confirm(request, "Remove member", f"{name} will lose access to {parish.name}.")


@superuser_only
def overseers(request):
    dioceses = Diocese.objects.prefetch_related("overseers", "parishes")
    return render(request, "platform/overseers.html", {"dioceses": dioceses, "tab": "overseers"})


@superuser_only
def overseer_add(request):
    form = OverseerForm(request.POST or None)
    url = reverse("core:overseers")
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        with transaction.atomic():
            user, password = data["user"], None
            if user is None:
                user, password = new_account(data)
            data["diocese"].overseers.add(user)
        record(request.user, "created", "Overseer", user.full_name, data["diocese"].name)
        if password:
            return render(request, "platform/_password.html", {"person": user, "password": password, "url": url})
        return go(request, url, f"{user.full_name} added.")
    return modal(request, form, "Add overseer", "Add overseer")


@superuser_only
def overseer_remove(request, pk):
    diocese = get_object_or_404(Diocese, pk=parse_uuid(request.GET.get("diocese")))
    user = get_object_or_404(diocese.overseers, pk=pk)
    if request.method == "POST":
        diocese.overseers.remove(user)
        record(request.user, "deleted", "Overseer", user.full_name, diocese.name)
        return go(request, reverse("core:overseers"), f"{user.full_name} removed.")
    return confirm(request, "Remove overseer", f"{user.full_name} will no longer see {diocese.name} parishes.")
