"""Permission-scoped historical membership and growth analytics."""
from datetime import timedelta

from django.db.models import Count, OuterRef, Q, Subquery
from django.db.models.functions import TruncMonth
from django.utils import timezone

from people.models import MembershipEvent


def _snapshot(parishes, as_of, outstation_id=None):
    """Count active members as at a date, including records later removed."""
    status_event = MembershipEvent.objects.filter(
        congregant_ref=OuterRef("congregant_ref"),
        parish_id__in=parishes.values("pk"),
        event_type__in=(MembershipEvent.REGISTERED, MembershipEvent.STATUS_CHANGED, MembershipEvent.STATUS_BASELINE, MembershipEvent.REMOVED),
        effective_date__lte=as_of,
    ).order_by("-effective_date", "-created_at")
    location_event = MembershipEvent.objects.filter(
        congregant_ref=OuterRef("congregant_ref"),
        parish_id__in=parishes.values("pk"),
        event_type__in=(MembershipEvent.REGISTERED, MembershipEvent.STATUS_CHANGED, MembershipEvent.STATUS_BASELINE, MembershipEvent.LOCATION_CHANGED),
        effective_date__lte=as_of,
    ).order_by("-effective_date", "-created_at")
    members = MembershipEvent.objects.filter(
        parish_id__in=parishes.values("pk"),
        event_type=MembershipEvent.REGISTERED,
        congregant_ref__isnull=False,
        effective_date__lte=as_of,
    ).order_by().values("congregant_ref").distinct().annotate(
        historical_status=Subquery(status_event.values("to_status")[:1]),
        historical_outstation=Subquery(location_event.values("to_outstation_ref")[:1]),
    )
    if outstation_id:
        members = members.filter(historical_outstation=outstation_id)
    return members.filter(historical_status="active").count()


def build_membership_history(parishes, start, end, outstation_id=None):
    """Return event-led growth metrics and active-member snapshots.

    Historical statuses for pre-existing records are reliable only from the
    migration baseline. Registration dates can be backfilled from created_at,
    but prior status changes cannot be reconstructed.
    """
    parish_ids = parishes.values("pk")
    events = MembershipEvent.objects.filter(
        parish_id__in=parish_ids,
        effective_date__gte=start,
        effective_date__lte=end,
    )
    if outstation_id:
        events = events.filter(Q(to_outstation_ref=outstation_id) | Q(from_outstation_ref=outstation_id))

    summary = events.aggregate(
        registrations=Count("pk", filter=Q(event_type=MembershipEvent.REGISTERED)),
        active_registrations=Count("pk", filter=Q(event_type=MembershipEvent.REGISTERED, to_status="active")),
        moved_away=Count("pk", filter=Q(event_type=MembershipEvent.STATUS_CHANGED, from_status="active", to_status="moved")),
        deceased=Count("pk", filter=Q(event_type=MembershipEvent.STATUS_CHANGED, from_status__in=("active", "moved"), to_status="deceased")),
        removed=Count("pk", filter=Q(event_type=MembershipEvent.REMOVED)),
        left_active=Count("pk", filter=(Q(event_type=MembershipEvent.STATUS_CHANGED, from_status="active", to_status__in=("moved", "deceased")) | Q(event_type=MembershipEvent.REMOVED, from_status="active"))),
        reactivated=Count("pk", filter=Q(event_type=MembershipEvent.STATUS_CHANGED, to_status="active") & Q(from_status__in=("moved", "deceased"))),
    )
    summary["net_active_change"] = summary["active_registrations"] - summary["left_active"] + summary["reactivated"]

    baseline_dates = MembershipEvent.objects.filter(
        parish_id__in=parish_ids,
        event_type=MembershipEvent.STATUS_BASELINE,
    ).values_list("effective_date", flat=True)
    if baseline_dates.exists():
        tracking_start = min(baseline_dates)
    else:
        first_event = MembershipEvent.objects.filter(parish_id__in=parish_ids).order_by("effective_date").values_list("effective_date", flat=True).first()
        tracking_start = first_event or timezone.localdate()
    snapshots_available = start > tracking_start and end >= tracking_start
    start_active = _snapshot(parishes, start - timedelta(days=1), outstation_id) if snapshots_available else None
    end_active = _snapshot(parishes, end, outstation_id) if end >= tracking_start else None

    # Keep the chart legible and bounded even when a user selects a long range.
    chart_start = max(start, end - timedelta(days=730))
    monthly = events.filter(
        effective_date__gte=chart_start,
        event_type__in=(MembershipEvent.REGISTERED, MembershipEvent.STATUS_CHANGED, MembershipEvent.REMOVED),
    ).annotate(
        month=TruncMonth("effective_date")
    ).values("month").annotate(
        registrations=Count("pk", filter=Q(event_type=MembershipEvent.REGISTERED)),
        active_registrations=Count("pk", filter=Q(event_type=MembershipEvent.REGISTERED, to_status="active")),
        moved_away=Count("pk", filter=Q(event_type=MembershipEvent.STATUS_CHANGED, from_status="active", to_status="moved")),
        deceased=Count("pk", filter=Q(event_type=MembershipEvent.STATUS_CHANGED, from_status__in=("active", "moved"), to_status="deceased")),
        removed=Count("pk", filter=Q(event_type=MembershipEvent.REMOVED)),
        left_active=Count("pk", filter=(Q(event_type=MembershipEvent.STATUS_CHANGED, from_status="active", to_status__in=("moved", "deceased")) | Q(event_type=MembershipEvent.REMOVED, from_status="active"))),
        reactivated=Count("pk", filter=Q(event_type=MembershipEvent.STATUS_CHANGED, to_status="active") & Q(from_status__in=("moved", "deceased"))),
    ).order_by("month")
    month_rows = []
    for row in monthly:
        month_rows.append({
            "label": row["month"].strftime("%b %Y"),
            "registrations": row["registrations"],
            "moved_away": row["moved_away"],
            "deceased": row["deceased"],
            "removed": row["removed"],
            "reactivated": row["reactivated"],
            "net_change": row["active_registrations"] - row["left_active"] + row["reactivated"],
        })

    return {
        "tracking_start": tracking_start,
        "snapshots_available": snapshots_available,
        "start_active": start_active,
        "end_active": end_active,
        "snapshot_change": (end_active - start_active) if start_active is not None and end_active is not None else None,
        "summary": summary,
        "months": month_rows,
        "chart_truncated": chart_start > start,
    }
