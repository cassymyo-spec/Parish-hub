"""Centralised hierarchical access policies for Parish Hub.

Views, templates, APIs and background tasks should call these policies rather
than interpreting role permissions or tenant IDs independently.
"""
from django.db.models import Q

from accounts.models import OrganizationMembership, ParishMembership
from accounts.permissions import OVERSIGHT_CODES
from core.models import Deanery, Parish


def accessible_parishes(user):
    """Active parishes explicitly covered by the user's active memberships."""
    qs = Parish.objects.filter(is_active=True)
    if not getattr(user, "is_authenticated", False) or not user.is_active:
        return qs.none()
    if user.is_superuser:
        return qs
    org = OrganizationMembership.objects.filter(user=user, is_active=True)
    direct = ParishMembership.objects.filter(user=user, is_active=True, parish__is_active=True).values("parish_id")
    dioceses = org.filter(scope_type=OrganizationMembership.DIOCESE).values("diocese_id")
    deaneries = org.filter(scope_type=OrganizationMembership.DEANERY).values("deanery_id")
    legacy_dioceses = user.dioceses.values("pk")
    return qs.filter(
        Q(pk__in=direct) | Q(diocese_id__in=dioceses) | Q(deanery_id__in=deaneries)
        | Q(diocese_id__in=legacy_dioceses)
    ).distinct()


def can_access_parish(user, parish):
    if not getattr(user, "is_authenticated", False) or not user.is_active or parish is None:
        return False
    if user.is_superuser:
        return True
    parish_id = getattr(parish, "pk", parish)
    return accessible_parishes(user).filter(pk=parish_id).exists()


def can_access_deanery(user, deanery):
    if not getattr(user, "is_authenticated", False) or not user.is_active or deanery is None:
        return False
    if user.is_superuser:
        return True
    deanery_obj = deanery if isinstance(deanery, Deanery) else Deanery.objects.filter(pk=deanery).first()
    if deanery_obj is None:
        return False
    return accessible_parishes(user).filter(deanery_id=deanery_obj.pk).exists()


def can_access_diocese(user, diocese):
    if not getattr(user, "is_authenticated", False) or not user.is_active or diocese is None:
        return False
    if user.is_superuser:
        return True
    diocese_id = getattr(diocese, "pk", diocese)
    return accessible_parishes(user).filter(diocese_id=diocese_id).exists() or user.dioceses.filter(pk=diocese_id).exists()


def can_access_outstation(user, outstation):
    return bool(outstation and can_access_parish(user, outstation.parish_id))


def has_hierarchical_scope(user):
    return bool(
        getattr(user, "is_authenticated", False) and not user.is_superuser
        and (user.organization_memberships.filter(is_active=True).exists() or user.dioceses.exists())
    )


def oversight_permissions_for(user, parish):
    """Only explicitly assigned read-only codes are inherited down the hierarchy."""
    if user.is_superuser:
        return set()
    if parish.diocese_id and user.dioceses.filter(pk=parish.diocese_id).exists():
        return set(OVERSIGHT_CODES)
    memberships = OrganizationMembership.objects.filter(user=user, is_active=True).select_related("diocese", "deanery")
    granted = set()
    for membership in memberships:
        if membership.covers_parish(parish):
            granted.update(set(membership.permissions or []) & set(OVERSIGHT_CODES))
    return granted


def permission_codes_for(user, parish):
    """Effective permission codes for one concrete parish context."""
    if not getattr(user, "is_authenticated", False) or not user.is_active or parish is None:
        return set()
    if user.is_superuser:
        from accounts.permissions import ALL_CODES
        return set(ALL_CODES)
    membership = ParishMembership.objects.filter(
        user=user, parish=parish, is_active=True
    ).select_related("role").first()
    if membership:
        return membership.role.codes if membership.role_id else set()
    return oversight_permissions_for(user, parish)


def has_permission(user, code):
    """Require identity, permission and active scope together.

    Hierarchical memberships are read-only. Writes require a direct active
    ParishMembership for the currently selected parish.
    """
    if not getattr(user, "is_authenticated", False) or not user.is_active:
        return False
    if user.is_superuser:
        return True
    if code.startswith("settings."):
        return False
    parish = getattr(user, "parish", None)
    if parish is None or not can_access_parish(user, parish):
        return False
    return code in permission_codes_for(user, parish)


def scope_queryset(user, queryset, *, parish_field="parish"):
    """Apply the central tenant boundary to any queryset with a parish FK."""
    if not getattr(user, "is_authenticated", False) or not user.is_active:
        return queryset.none()
    if user.is_superuser:
        return queryset
    allowed = accessible_parishes(user).values("pk")
    return queryset.filter(**{f"{parish_field}__in": allowed})
