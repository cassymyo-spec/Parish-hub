from datetime import date, timedelta

from django.db.models import Count, Q
from django.utils import timezone

from access_control.policies import accessible_parishes
from core.models import Deanery, Diocese, Outstation
from people.models import Congregant
from .comparisons import build_comparisons
from .membership_history import build_membership_history


def _parse_date(value, fallback):
    try:
        return date.fromisoformat(value) if value else fallback
    except (TypeError, ValueError):
        return fallback


def build_overview(user, params):
    """Build a permission-scoped institutional and membership snapshot."""
    today = timezone.localdate()
    default_start = today.replace(month=1, day=1)
    start = min(_parse_date(params.get("start"), default_start), today)
    end = min(_parse_date(params.get("end"), today), today)
    if start > end:
        start, end = end, start
    # Bound date windows to keep expensive historical scans predictable.
    if (end - start).days > 3660:
        start = end - timedelta(days=3660)

    allowed = accessible_parishes(user).select_related("diocese", "deanery")
    diocese_id = params.get("diocese", "")
    deanery_id = params.get("deanery", "")
    parish_id = params.get("parish", "")
    outstation_id = params.get("outstation", "")

    all_dioceses = Diocese.objects.filter(parishes__in=allowed).distinct().order_by("name")
    all_deaneries = Deanery.objects.filter(parishes__in=allowed, is_active=True).distinct().order_by("name")
    all_parishes = allowed.order_by("name")
    dioceses, deaneries, parishes = all_dioceses, all_deaneries, all_parishes
    outstations = Outstation.objects.filter(parish__in=allowed, is_active=True).select_related("parish").order_by("parish__name", "name")

    if diocese_id and all_dioceses.filter(pk=diocese_id).exists():
        parishes = parishes.filter(diocese_id=diocese_id)
        deaneries = deaneries.filter(diocese_id=diocese_id)
        outstations = outstations.filter(parish__diocese_id=diocese_id)
    else:
        diocese_id = ""
    if deanery_id and all_deaneries.filter(pk=deanery_id).exists() and (not diocese_id or all_deaneries.filter(pk=deanery_id, diocese_id=diocese_id).exists()):
        parishes = parishes.filter(deanery_id=deanery_id)
        deaneries = deaneries.filter(pk=deanery_id)
        outstations = outstations.filter(parish__deanery_id=deanery_id)
    else:
        deanery_id = ""
    if parish_id and parishes.filter(pk=parish_id).exists():
        parishes = parishes.filter(pk=parish_id)
        outstations = outstations.filter(parish_id=parish_id)
    else:
        parish_id = ""

    parish_ids = parishes.values("pk")
    people = Congregant.objects.filter(parish_id__in=parish_ids)
    comparison_outstations = outstations
    if outstation_id and outstations.filter(pk=outstation_id).exists():
        outstations = outstations.filter(pk=outstation_id)
        people = people.filter(outstation_id=outstation_id)
    else:
        outstation_id = ""

    membership = people.aggregate(
        registered=Count("pk"),
        active=Count("pk", filter=Q(status="active")),
        moved=Count("pk", filter=Q(status="moved")),
        deceased=Count("pk", filter=Q(status="deceased")),
        male=Count("pk", filter=Q(gender="M")),
        female=Count("pk", filter=Q(gender="F")),
        missing_gender=Count("pk", filter=Q(gender="")),
        missing_dob=Count("pk", filter=Q(date_of_birth__isnull=True)),
        new_in_period=Count("pk", filter=Q(created_at__date__gte=start, created_at__date__lte=end)),
    )
    total = membership["registered"] or 0
    membership["gender_unspecified"] = membership.pop("missing_gender")
    membership["gender_recorded"] = membership["male"] + membership["female"]
    membership["gender_coverage_percent"] = round(membership["gender_recorded"] * 100 / total) if total else 0
    membership["dob_missing_percent"] = round(membership["missing_dob"] * 100 / total) if total else 0

    outstation_distribution = list(
        people.values("outstation__name", "parish__name")
        .annotate(total=Count("pk"))
        .order_by("parish__name", "outstation__name")[:100]
    )
    unassigned = people.filter(outstation__isnull=True).count()

    # Counts describe the selected scope, while filter options remain within the
    # user's complete accessible hierarchy so the scope can be changed safely.
    scoped_dioceses = Diocese.objects.filter(parishes__in=parishes).distinct()
    scoped_deaneries = Deanery.objects.filter(parishes__in=parishes, is_active=True).distinct()
    return {
        "filters": {"start": start, "end": end, "diocese": diocese_id, "deanery": deanery_id, "parish": parish_id, "outstation": outstation_id},
        "dioceses": dioceses,
        "deaneries": deaneries,
        "parishes": parishes,
        "outstations": outstations,
        "scope": {
            "dioceses": scoped_dioceses.count(),
            "deaneries": scoped_deaneries.count(),
            "parishes": parishes.count(),
            "outstations": outstations.count(),
        },
        "membership": membership,
        "comparisons": build_comparisons(parishes, comparison_outstations, {"diocese": diocese_id, "deanery": deanery_id, "parish": parish_id}, start, end),
        "membership_history": build_membership_history(parishes, start, end, outstation_id or None),
        "outstation_distribution": outstation_distribution,
        "unassigned_outstation_members": unassigned,
        "data_quality": {
            "missing_birth_dates": membership["missing_dob"],
            "missing_gender": membership["gender_unspecified"],
            "unassigned_outstation_members": unassigned,
        },
    }
