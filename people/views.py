from uuid import UUID

from django.db.models import Count, Q
from django.http import JsonResponse

from accounts.views import parse_uuid
from core.crud import Resource, location_q, scope_outstation
from accounts.services import current_parish, record

from .forms import CongregantForm, FamilyForm, SectionForm, member_formset
from .models import Congregant, Family, Section


def station_section_filters(request, qs):
    station = request.GET.get("station")
    if station == "main":
        qs = qs.filter(outstation__isnull=True)
    elif station:
        qs = qs.filter(outstation_id=station)
    section = request.GET.get("section")
    if section:
        qs = qs.filter(section_id=section)
    return qs


def parish_sections(parish):
    return Section.objects.filter(parish=parish)


# Congregants ---------------------------------------------------------------
def congregant_qs(user, parish):
    qs = Congregant.objects.filter(parish=parish)
    qs = scope_outstation(qs, user)
    return qs.select_related("outstation", "section", "family", "baptism", "confirmation")


def congregant_lookup(request):
    """Small, scoped JSON list used by searchable person fields."""
    user = request.user
    if not user.is_authenticated:
        return JsonResponse({"detail": "Authentication required."}, status=403)
    from access_control.policies import has_permission
    if not any(has_permission(user, code) for code in (
        "sacraments.view", "sacraments.create", "sacraments.edit",
        "congregants.view", "finance.create", "finance.edit",
    )):
        return JsonResponse({"detail": "Not allowed."}, status=403)
    parish = current_parish(user)
    if parish is None:
        return JsonResponse({"results": [], "more": False})

    qs = Congregant.objects.filter(parish=parish).select_related("outstation")
    location = location_q(user, "outstation")
    if location is not None:
        qs = qs.filter(location)

    scope = request.GET.get("scope", "")
    scope_q = Q()
    if scope == "unbaptised":
        scope_q = Q(baptism__isnull=True)
    elif scope == "confirmable":
        scope_q = Q(baptism__isnull=False, confirmation__isnull=True)
    elif scope == "communicable":
        scope_q = Q(baptism__isnull=False, first_communion__isnull=True)
    elif scope == "baptised":
        scope_q = Q(baptism__isnull=False)
    elif scope == "groom":
        scope_q = Q(gender__in=["M", ""])
    elif scope == "bride":
        scope_q = Q(gender__in=["F", ""])

    include_id = None
    include = (request.GET.get("include") or "").strip()
    if include:
        try:
            include_id = UUID(include)
        except ValueError:
            include_id = None
    if include_id:
        qs = qs.filter(scope_q | Q(pk=include_id))
    elif scope_q:
        qs = qs.filter(scope_q)

    for part in (request.GET.get("q") or "").strip().split()[:5]:
        qs = qs.filter(Q(first_name__icontains=part) | Q(last_name__icontains=part) | Q(phone__icontains=part))

    rows = list(qs.order_by("last_name", "first_name")[:26])
    more = len(rows) > 25
    return JsonResponse({
        "results": [
            {
                "id": str(c.pk),
                "label": c.choice_label,
                "name": c.full_name,
                "meta": c.lookup_meta,
                "initials": c.initials,
            }
            for c in rows[:25]
        ],
        "more": more,
    })


def congregant_filters(request, qs):
    qs = station_section_filters(request, qs)
    status = request.GET.get("status")
    if status:
        qs = qs.filter(status=status)
    sacrament = request.GET.get("sacrament")
    if sacrament == "baptised":
        qs = qs.filter(baptism__isnull=False)
    elif sacrament == "unbaptised":
        qs = qs.filter(baptism__isnull=True)
    elif sacrament == "confirmed":
        qs = qs.filter(confirmation__isnull=False)
    elif sacrament == "unconfirmed":
        qs = qs.filter(baptism__isnull=False, confirmation__isnull=True)
    return qs


def congregant_extras(request, parish):
    base = congregant_qs(request.user, parish) if parish else Congregant.objects.none()
    stats = base.aggregate(
        total=Count("pk"),
        baptised=Count("pk", filter=Q(baptism__isnull=False)),
        confirmed=Count("pk", filter=Q(confirmation__isnull=False)),
        active=Count("pk", filter=Q(status="active")),
    )
    return {"stats": stats, "sections": parish_sections(parish) if parish else []}


def congregant_initial(request, parish):
    fid = parse_uuid(request.GET.get("family"))
    family = Family.objects.filter(parish=parish, pk=fid).first() if fid else None
    if not family:
        return None
    return {
        "family": family.pk,
        "last_name": family.name,
        "outstation": family.outstation_id,
        "section": family.section_id,
        "address": family.address,
        "phone": family.phone,
        "relationship": "child" if family.members.exists() else "head",
    }


def congregant_contributions(obj):
    from finance.models import FinanceTransaction

    rows = list(
        FinanceTransaction.objects.filter(parish_id=obj.parish_id, congregant=obj, status="posted")
        .select_related("category", "account").order_by("-date", "-created_at")
    )
    totals = {}
    for row in rows:
        entry = totals.setdefault(row.category_id, {"name": row.category.short_name, "total": 0, "count": 0})
        entry["total"] += row.amount
        entry["count"] += 1
    return {
        "contributions": rows,
        "contribution_totals": list(totals.values()),
        "contribution_total": sum((r.amount for r in rows), 0),
    }


def congregant_detail(request, obj):
    marriages = list(obj.marriages_as_groom.all()) + list(obj.marriages_as_bride.all())
    ctx = {
        "baptism": getattr(obj, "baptism", None),
        "confirmation": getattr(obj, "confirmation", None),
        "marriages": marriages,
        "communion": getattr(obj, "first_communion", None),
        "ordinations": obj.ordinations.all(),
    }
    from access_control.policies import has_permission
    if has_permission(request.user, "finance.view"):
        ctx.update(congregant_contributions(obj))
    return ctx


congregants = Resource(
    key="congregant", ns="people", prefix="congregants", model=Congregant, form=CongregantForm,
    perm="congregants", label="congregant", plural="congregants", heading="Congregants",
    subtitle="Everyone who belongs to the parish and its outstations.",
    queryset=congregant_qs, rows_template="people/_congregant_rows.html", detail_template="people/_congregant_detail.html",
    filters_template="people/_congregant_filters.html", apply_filters=congregant_filters, extras=congregant_extras,
    search=["first_name", "last_name", "phone", "national_id", "family__name"], search_hint="Search name, phone, ID or family",
    tabs="people", tab_active="people:congregant_list", initial=congregant_initial, detail_ctx=congregant_detail,
    layout=[
        "Personal details", ["first_name", "last_name"], ["gender"], ["date_of_birth", "phone"], ["email", "national_id"], ["occupation", "address"],
        "Belonging", ["outstation"], ["section"], ["family"], ["relationship"], ["status"],
    ],
    protected_msg="This person has sacrament or finance records. Mark them as moved or deceased instead of deleting.",
    delete_note="People with sacrament or finance records cannot be deleted.",
)


# Families -------------------------------------------------------------------
def family_qs(user, parish):
    qs = scope_outstation(Family.objects.filter(parish=parish), user)
    return qs.select_related("outstation", "section").annotate(member_count=Count("members")).prefetch_related("members")


def family_extras(request, parish):
    return {"sections": parish_sections(parish) if parish else []}


def family_detail(request, obj):
    return {"members": obj.members.select_related("baptism", "confirmation").order_by("date_of_birth")}


class FamilyResource(Resource):
    """Family form that also creates and edits the household's members (each one is a congregant)."""

    extra_template = "people/_family_members.html"

    def make_extra(self, request, parish, obj):
        creating = obj is None
        queryset = Congregant.objects.none() if creating else obj.members.order_by("date_of_birth", "first_name")
        kwargs = {"queryset": queryset, "prefix": "members"}
        data = request.POST if request.method == "POST" else None
        return member_formset(0)(data, **kwargs)

    def save_extra(self, formset, family, request, parish):
        for form in formset.forms:
            if formset._should_delete_form(form):
                if not form.instance._state.adding:  # taking someone out of a family never deletes the person
                    Congregant.objects.filter(pk=form.instance.pk).update(family=None, relationship="")
                continue
            if not form.has_changed():
                continue
            is_new = form.instance._state.adding
            member = form.save(commit=False)
            member.parish = parish
            member.family = family
            member.last_name = (member.last_name or "").strip() or family.name
            if not member.address:
                member.address = family.address
            member.save()
            if is_new:
                record(request.user, "created", "Congregant", member.full_name, f"Member of {family}")
        family.members.update(outstation_id=family.outstation_id, section_id=family.section_id)


families = FamilyResource(
    key="family", ns="people", prefix="families", model=Family, form=FamilyForm,
    perm="families", label="family", plural="families", heading="Congregants",
    subtitle="Households grouped by outstation and section.",
    queryset=family_qs, rows_template="people/_family_rows.html", detail_template="people/_family_detail.html",
    filters_template="people/_congregant_filters_light.html", apply_filters=station_section_filters, extras=family_extras,
    search=["name", "phone", "address"], search_hint="Search family, phone or address",
    tabs="people", tab_active="people:family_list", detail_ctx=family_detail, form_size="modal-lg",
    layout=["Household", ["name"], ["outstation"], ["section"], ["address", "phone"]],
    delete_note="Members stay in the register but are no longer linked to this family.",
)


# Sections -------------------------------------------------------------------
def section_qs(user, parish):
    qs = scope_outstation(Section.objects.filter(parish=parish), user)
    return qs.select_related("outstation").annotate(family_count=Count("families", distinct=True), member_count=Count("congregants", distinct=True))


def section_filters(request, qs):
    return station_section_filters(request, qs)


def section_detail(request, obj):
    return {"families": obj.families.annotate(member_count=Count("members"))[:50], "member_total": obj.congregants.count()}


sections = Resource(
    key="section", ns="people", prefix="sections", model=Section, form=SectionForm,
    perm="families", label="section", plural="sections", heading="Congregants",
    subtitle="Pastoral sections and small communities.",
    queryset=section_qs, rows_template="people/_section_rows.html", detail_template="people/_section_detail.html",
    filters_template="people/_station_filter.html", apply_filters=section_filters,
    search=["name", "leader_name"], search_hint="Search section or leader",
    tabs="people", tab_active="people:section_list", detail_ctx=section_detail, form_size="",
    layout=[["name"], ["outstation"], ["leader_name"]],
    delete_note="Families and people in it stay in the register without a section.",
)

RESOURCES = [congregants, families, sections]
