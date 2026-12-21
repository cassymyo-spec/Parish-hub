from pathlib import Path

from django.db.models import Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, render

from accounts.permissions import require
from accounts.services import current_parish, record
from core.crud import Resource, location_q

from .forms import BaptismForm, ConfirmationForm, FirstCommunionForm, MarriageForm, OrdinationForm
from .models import Baptism, Confirmation, FirstCommunion, Marriage, Ordination


def person_scoped(model):
    def qs(user, parish):
        base = model.objects.filter(parish=parish).select_related("congregant")
        q = location_q(user, "congregant__outstation")
        return base.filter(q) if q is not None else base

    return qs


def marriage_qs(user, parish):
    base = Marriage.objects.filter(parish=parish).select_related("groom", "bride")
    groom, bride = location_q(user, "groom__outstation"), location_q(user, "bride__outstation")
    return base.filter(groom | bride) if groom is not None else base


def year_filter(request, qs):
    year = request.GET.get("year", "")
    return qs.filter(date__year=year) if year.isdigit() else qs


def year_extras(queryset):
    def extras(request, parish):
        years = queryset(request.user, parish).dates("date", "year", order="DESC") if parish else []
        return {"years": [d.year for d in years]}

    return extras


def scan_context(obj):
    return {"certificate_file": obj.certificate_file, "certificate_is_image": obj.certificate_is_image}


def rows_baptism(request, obj):
    c = obj.congregant
    return {"fields": [
        ("Person", c.full_name), ("Date", obj.date), ("Place", obj.place), ("Baptised by", obj.minister),
        ("Father", obj.father_name), ("Mother", obj.mother_name), ("Godparents", obj.godparents),
        ("Register no.", obj.register_no), ("Certificate no.", obj.certificate_no), ("Notes", obj.notes),
    ], "person": c, **scan_context(obj)}


def rows_confirmation(request, obj):
    c = obj.congregant
    return {"fields": [
        ("Person", c.full_name), ("Date", obj.date), ("Place", obj.place), ("Confirmed by", obj.minister),
        ("Confirmation name", obj.confirmation_name), ("Sponsor", obj.sponsor),
        ("Register no.", obj.register_no), ("Certificate no.", obj.certificate_no), ("Notes", obj.notes),
    ], "person": c, **scan_context(obj)}


def rows_marriage(request, obj):
    return {"fields": [
        ("Groom", obj.groom_name), ("Bride", obj.bride_name), ("Date", obj.date), ("Place", obj.place),
        ("Officiating minister", obj.minister), ("Witnesses", obj.witnesses),
        ("Register no.", obj.register_no), ("Certificate no.", obj.certificate_no), ("Notes", obj.notes),
    ], "person": None, **scan_context(obj)}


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
    layout=[
        "Who", ["congregant"],
        "Baptism", ["date", "place"], ["minister", "register_no"],
        ["father_name", "mother_name"], ["godparents"], ["notes"],
        "Certificate copy", ["certificate_file"],
    ],
    **COMMON,
)
confirmations = Resource(
    key="confirmation", prefix="confirmations", model=Confirmation, form=ConfirmationForm, label="confirmation", plural="confirmations",
    subtitle="Confirmation register for baptised parishioners.", queryset=person_scoped(Confirmation),
    extras=year_extras(person_scoped(Confirmation)), search=["congregant__first_name", "congregant__last_name", "certificate_no", "register_no", "minister"],
    search_hint="Search name, certificate or register no.", tab_active="sacraments:confirmation_list", detail_ctx=rows_confirmation,
    initial=initial_for("congregant"),
    layout=[
        "Who", ["congregant"],
        "Confirmation", ["date", "place"], ["minister", "register_no"],
        ["confirmation_name", "sponsor"], ["notes"],
        "Certificate copy", ["certificate_file"],
    ],
    **COMMON,
)
marriages = Resource(
    key="marriage", prefix="marriages", model=Marriage, form=MarriageForm, label="marriage", plural="marriages",
    subtitle="Marriage register. Choose spouses from the register or type an outside spouse.", queryset=marriage_qs,
    extras=year_extras(marriage_qs), search=["groom_name", "bride_name", "certificate_no", "register_no", "minister"],
    search_hint="Search spouse, certificate or register no.", tab_active="sacraments:marriage_list", detail_ctx=rows_marriage,
    initial=initial_for(),
    layout=[
        "Couple", ["groom", "bride"], ["groom_name", "bride_name"],
        "Marriage", ["date", "place"], ["minister", "register_no"], ["witnesses"], ["notes"],
        "Certificate copy", ["certificate_file"],
    ],
    **COMMON,
)

def simple_rows(obj, *extra):
    return {"fields": [
        ("Person", obj.congregant.full_name), *extra, ("Date", obj.date), ("Place", obj.place), ("Minister", obj.minister),
        ("Register no.", obj.register_no), ("Certificate no.", obj.certificate_no), ("Notes", obj.notes),
    ], "person": obj.congregant, **scan_context(obj)}


def person_resource(key, prefix, model, form, label, plural, tab, rows, extra_row=()):
    return Resource(
        key=key, prefix=prefix, model=model, form=form, label=label, plural=plural,
        subtitle=f"{label.capitalize()} register.", queryset=person_scoped(model), extras=year_extras(person_scoped(model)),
        search=["congregant__first_name", "congregant__last_name", "certificate_no", "register_no", "minister"],
        search_hint="Search name, certificate or register no.", tab_active=tab, detail_ctx=rows, initial=initial_for("congregant"),
        layout=["Who", ["congregant"], label.capitalize(), *extra_row, ["date", "place"], ["minister", "register_no"], ["notes"],
                "Certificate copy", ["certificate_file"]],
        **COMMON,
    )


communions = person_resource("communion", "first-communions", FirstCommunion, FirstCommunionForm, "first communion", "first communions",
                             "sacraments:communion_list", lambda request, obj: simple_rows(obj))
ordinations = person_resource("ordination", "ordinations", Ordination, OrdinationForm, "ordination", "ordinations",
                              "sacraments:ordination_list", lambda request, obj: simple_rows(obj, ("Ordained as", obj.get_order_display())), [["order"]])

RESOURCES = [baptisms, communions, confirmations, marriages, ordinations]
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


@require("sacraments.view")
def certificate_file(request, kind, pk):
    cfg = BY_KIND.get(kind)
    if cfg is None:
        raise Http404
    parish = current_parish(request.user)
    obj = get_object_or_404(cfg.queryset(request.user, parish), pk=pk)
    if not obj.certificate_file:
        raise Http404
    extension = Path(obj.certificate_file.name).suffix.lower()
    filename = f"{obj.certificate_no or 'certificate'}{extension}"
    return FileResponse(
        obj.certificate_file.open("rb"),
        as_attachment=False,
        filename=filename,
        content_type=obj.certificate_content_type,
    )
