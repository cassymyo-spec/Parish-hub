"""Permission-scoped organisational performance comparisons."""

from django.db.models import Count, F, Q

from core.models import Deanery, Diocese, Outstation


def _rows(queryset, relation, name_field, start, end, scope_filter=None):
    """Aggregate comparable membership indicators for one organisational level."""
    registered = f"{relation}__pk"
    status = f"{relation}__status"
    gender = f"{relation}__gender"
    created = f"{relation}__created_at__date"
    scope_q = Q(**scope_filter) if scope_filter else Q()
    rows = queryset.annotate(
        registered=Count(registered, filter=scope_q, distinct=True),
        active=Count(registered, filter=scope_q & Q(**{status: "active"}), distinct=True),
        new_in_period=Count(
            registered,
            filter=scope_q & Q(**{f"{created}__gte": start, f"{created}__lte": end}),
            distinct=True,
        ),
        male=Count(registered, filter=scope_q & Q(**{gender: "M"}), distinct=True),
        female=Count(registered, filter=scope_q & Q(**{gender: "F"}), distinct=True),
    ).annotate(peer_name=F(name_field)).values(
        "pk", "registered", "active", "new_in_period", "male", "female", "peer_name"
    )

    result = []
    for item in rows.order_by("-registered", "peer_name")[:100]:
        total = item["registered"] or 0
        recorded_gender = item["male"] + item["female"]
        item["name"] = item.pop("peer_name")
        item["gender_coverage_percent"] = round(recorded_gender * 100 / total) if total else 0
        item["active_percent"] = round(item["active"] * 100 / total) if total else 0
        result.append(item)
    return result


def build_comparisons(parishes, outstations, filters, start, end):
    """Choose the peer level from the current hierarchy filter and aggregate it.

    A diocese filter compares its deaneries; a deanery compares its parishes;
    a parish compares its outstations. With no parent filter, the highest
    useful level represented by the accessible parish scope is selected. The
    outstation filter intentionally does not narrow the peer list, so selecting
    one station does not remove its peers. Parent-level aggregates explicitly
    constrain their congregant joins to the accessible parish queryset.
    """
    if filters.get("parish"):
        level = "outstation"
        label = "Outstation performance"
        peers = _rows(outstations, "congregants", "name", start, end)
    elif filters.get("deanery"):
        level = "parish"
        label = "Parish performance"
        peers = _rows(parishes, "congregants", "name", start, end)
    elif filters.get("diocese"):
        level = "deanery"
        label = "Deanery performance"
        deaneries = Deanery.objects.filter(parishes__in=parishes, is_active=True).distinct()
        peers = _rows(deaneries, "parishes__congregants", "name", start, end, {"parishes__congregants__parish_id__in": parishes.values("pk")})
    else:
        accessible_dioceses = Diocese.objects.filter(parishes__in=parishes).distinct()
        accessible_deaneries = Deanery.objects.filter(parishes__in=parishes, is_active=True).distinct()
        if accessible_dioceses.count() > 1:
            level = "diocese"
            label = "Diocese performance"
            peers = _rows(accessible_dioceses, "parishes__congregants", "name", start, end, {"parishes__congregants__parish_id__in": parishes.values("pk")})
        elif accessible_deaneries.count() > 1:
            level = "deanery"
            label = "Deanery performance"
            peers = _rows(accessible_deaneries, "parishes__congregants", "name", start, end, {"parishes__congregants__parish_id__in": parishes.values("pk")})
        else:
            level = "parish"
            label = "Parish performance"
            peers = _rows(parishes, "congregants", "name", start, end)

    return {
        "level": level,
        "label": label,
        "rows": peers,
        "total_entities": len(peers),
        "truncated": len(peers) == 100,
    }
