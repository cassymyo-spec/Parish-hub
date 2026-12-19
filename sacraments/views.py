from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, render

from accounts.permissions import require
from accounts.services import current_parish, record
from core.crud import Resource, restricted_outstations

from .forms import BaptismForm, ConfirmationForm, MarriageForm
from .models import Baptism, Confirmation, Marriage


def person_scoped(model):
    def qs(user, parish):
        base = model.objects.filter(parish=parish).select_related("congregant")
        ids = restricted_outstations(user)
        return base.filter(congregant__outstation__in=ids) if ids else base

    return qs


def marriage_qs(user, parish):
    base = Marriage.objects.filter(parish=parish).select_related("groom", "bride")
    ids = restricted_outstations(user)
    if ids:
        base = base.filter(Q(groom__outstation__in=ids) | Q(bride__outstation__in=ids))
    return base


def year_filter(request, qs):
    year = request.GET.get("year", "")
    return qs.filter(date__year=year) if year.isdigit() else qs


def year_extras(queryset):
    def extras(request, parish):
        years = queryset(request.user, parish).dates("date", "year", order="DESC") if parish else []
        return {"years": [d.year for d in years]}

    return extras


def rows_baptism(request, obj):
    c = obj.congregant
    return {"fields": [
        ("Person", c.full_name), ("Date", obj.date), ("Place", obj.place), ("Baptised by", obj.minister),
        ("Father", obj.father_name), ("Mother", obj.mother_name), ("Godparents", obj.godparents),
        ("Register no.", obj.register_no), ("Certificate no.", obj.certificate_no), ("Notes", obj.notes),
    ], "person": c}


def rows_confirmation(request, obj):
    c = obj.congregant
    return {"fields": [
        ("Person", c.full_name), ("Date", obj.date), ("Place", obj.place), ("Confirmed by", obj.minister),
        ("Confirmation name", obj.confirmation_name), ("Sponsor", obj.sponsor),
        ("Register no.", obj.register_no), ("Certificate no.", obj.certificate_no), ("Notes", obj.notes),
    ], "person": c}


def rows_marriage(request, obj):
    return {"fields": [
        ("Groom", obj.groom_name), ("Bride", obj.bride_name), ("Date", obj.date), ("Place", obj.place),
        ("Officiating minister", obj.minister), ("Witnesses", obj.witnesses),
        ("Register no.", obj.register_no), ("Certificate no.", obj.certificate_no), ("Notes", obj.notes),
    ], "person": None}


def initial_for(*keys):
    def initial(request, parish):
        data = {"place": parish.name}
        if "congregant" in keys and request.GET.get("congregant"):
            data["congregant"] = request.GET["congregant"]
        return data

    return initial


COMMON = dict(
    ns="sacraments", perm="sacraments", rows_template="sacraments/_rows.html", detail_template="sacraments/_detail.html",
    filters_template="sacraments/_year_filter.html", apply_filters=year_filter, tabs="sacraments", heading="Sacraments", form_size="modal-lg",
    delete_note="The certificate number is not reused.",
)

baptisms = Resource(
    key="baptism", prefix="baptisms", model=Baptism, form=BaptismForm, label="baptism", plural="baptisms",
    subtitle="Baptism register. Certificates are numbered automatically.", queryset=person_scoped(Baptism),
    extras=year_extras(person_scoped(Baptism)), search=["congregant__first_name", "congregant__last_name", "certificate_no", "register_no", "minister"],
    search_hint="Search name, certificate or register no.", tab_active="sacraments:baptism_list", detail_ctx=rows_baptism,
    initial=initial_for("congregant"),
    layout=["Who", ["congregant"], "Baptism", ["date", "place"], ["minister", "register_no"], "Family", ["father_name", "mother_name"], ["godparents"], ["notes"]],
    **COMMON,
)
confirmations = Resource(
    key="confirmation", prefix="confirmations", model=Confirmation, form=ConfirmationForm, label="confirmation", plural="confirmations",
    subtitle="Confirmation register for baptised parishioners.", queryset=person_scoped(Confirmation),
    extras=year_extras(person_scoped(Confirmation)), search=["congregant__first_name", "congregant__last_name", "certificate_no", "register_no", "minister"],
    search_hint="Search name, certificate or register no.", tab_active="sacraments:confirmation_list", detail_ctx=rows_confirmation,
    initial=initial_for("congregant"),
    layout=["Who", ["congregant"], "Confirmation", ["date", "place"], ["minister", "register_no"], ["confirmation_name", "sponsor"], ["notes"]],
    **COMMON,
)
marriages = Resource(
    key="marriage", prefix="marriages", model=Marriage, form=MarriageForm, label="marriage", plural="marriages",
    subtitle="Marriage register. Choose spouses from the register or type an outside spouse.", queryset=marriage_qs,
    extras=year_extras(marriage_qs), search=["groom_name", "bride_name", "certificate_no", "register_no", "minister"],
    search_hint="Search spouse, certificate or register no.", tab_active="sacraments:marriage_list", detail_ctx=rows_marriage,
    initial=initial_for(),
    layout=["Couple", ["groom", "groom_name"], ["bride", "bride_name"], "Marriage", ["date", "place"], ["minister", "register_no"], ["witnesses"], ["notes"]],
    **COMMON,
)

RESOURCES = [baptisms, confirmations, marriages]
BY_KIND = {r.key: r for r in RESOURCES}


@require("certificates.view")
def certificate(request, kind, pk):
    cfg = BY_KIND.get(kind)
    if cfg is None:
        raise Http404
    parish = current_parish(request.user)
    obj = get_object_or_404(cfg.queryset(request.user, parish), pk=pk)
    record(request.user, "printed", "Certificate", obj.certificate_no, str(obj))
    return render(request, f"sacraments/certificate_{kind}.html", {"obj": obj, "parish": parish, "kind": kind})
