from core.modal import modal_form
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.mail import send_mail
from django.db import transaction
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST
from access_control.policies import accessible_parishes, has_permission, permission_codes_for
from accounts.permissions import forbidden, require
from accounts.models import ParishMembership, OrganizationMembership
from accounts.services import record
from core.models import Parish
from .forms import AnnouncementForm
from .models import Announcement, Notification


def announcement_scope_filter(user):
    if user.is_superuser: return Q()
    parishes = accessible_parishes(user)
    ids = [p.pk for p in parishes if "communications.view" in permission_codes_for(user, p)]
    allowed = Parish.objects.filter(pk__in=ids)
    return (Q(scope_type=Announcement.PARISH, parish__in=allowed)
            | Q(scope_type=Announcement.OUTSTATION, outstation__parish__in=allowed)
            | Q(scope_type=Announcement.DEANERY, deanery_id__in=allowed.values("deanery_id"))
            | Q(scope_type=Announcement.DIOCESE, diocese_id__in=allowed.values("diocese_id")))


def can_manage_announcement(user, announcement):
    if user.is_superuser: return True
    parish = getattr(user, "parish", None)
    if not parish or not has_permission(user, "communications.create") and not has_permission(user, "communications.edit"):
        return False
    if announcement.scope_type == Announcement.PARISH:
        restricted = bool(user.outstation_ids or user.main_church_access) and not user.is_parish_admin
        return announcement.parish_id == parish.pk and (user.is_parish_admin or user.main_church_access or not restricted)
    if announcement.scope_type == Announcement.OUTSTATION:
        restricted = bool(user.outstation_ids or user.main_church_access) and not user.is_parish_admin
        return announcement.outstation.parish_id == parish.pk and (not restricted or announcement.outstation_id in user.outstation_ids)
    return False


def _announcement(request, pk):
    return get_object_or_404(Announcement.objects.filter(announcement_scope_filter(request.user)).select_related("diocese", "deanery", "parish", "outstation", "created_by", "meeting", "document"), pk=pk)


def _recipients(announcement):
    memberships = ParishMembership.objects.filter(is_active=True, user__is_active=True).select_related("user", "parish").distinct()
    if announcement.scope_type == Announcement.PARISH:
        memberships = memberships.filter(parish_id=announcement.parish_id)
    elif announcement.scope_type == Announcement.OUTSTATION:
        memberships = memberships.filter(parish_id=announcement.outstation.parish_id).filter(Q(outstations=announcement.outstation) | Q(main_church_access=True) | Q(role__grants_all=True))
    elif announcement.scope_type == Announcement.DEANERY:
        memberships = memberships.filter(parish__deanery_id=announcement.deanery_id)
    else:
        memberships = memberships.filter(parish__diocese_id=announcement.diocese_id)
    recipients = {m.user_id: m.user for m in memberships}
    # Diocesan and deanery oversight accounts are also legitimate recipients
    # of notices addressed to their organisation, even without parish access.
    if announcement.scope_type == Announcement.DEANERY:
        org_users = OrganizationMembership.objects.filter(
            scope_type=OrganizationMembership.DEANERY, deanery_id=announcement.deanery_id,
            is_active=True, user__is_active=True,
        ).select_related("user")
        recipients.update({m.user_id: m.user for m in org_users})
    elif announcement.scope_type == Announcement.DIOCESE:
        org_users = OrganizationMembership.objects.filter(
            scope_type=OrganizationMembership.DIOCESE, diocese_id=announcement.diocese_id,
            is_active=True, user__is_active=True,
        ).select_related("user")
        recipients.update({m.user_id: m.user for m in org_users})
    return recipients


def _publish(announcement):
    if announcement.status == Announcement.PUBLISHED: return 0
    users = _recipients(announcement)
    with transaction.atomic():
        for user in users.values():
            Notification.objects.get_or_create(announcement=announcement, recipient=user)
        announcement.status = Announcement.PUBLISHED
        announcement.published_at = timezone.now()
        announcement.save(update_fields=["status", "published_at", "updated_at"])
    if announcement.send_email:
        for user in users.values():
            if not user.email: continue
            try:
                send_mail(announcement.title, announcement.body, None, [user.email], fail_silently=False)
                Notification.objects.filter(announcement=announcement, recipient=user).update(email_sent_at=timezone.now(), email_error="")
            except Exception as exc:
                Notification.objects.filter(announcement=announcement, recipient=user).update(email_error=str(exc)[:300])
    return len(users)

@login_required
@require("communications.view")
def announcement_list(request):
    items = Announcement.objects.filter(announcement_scope_filter(request.user)).select_related("parish", "outstation", "deanery", "diocese")
    return render(request, "communications/list.html", {"announcements": items, "can_create": has_permission(request.user, "communications.create")})

@login_required
@require("communications.create")
@modal_form
def announcement_create(request):
    form = AnnouncementForm(request.POST or None, user=request.user)
    if request.method == "POST" and form.is_valid():
        item = form.save(commit=False)
        item.created_by = request.user
        if not can_manage_announcement(request.user, item): return forbidden(request)
        if item.publish_at and item.publish_at > timezone.now(): item.status = Announcement.SCHEDULED
        item.save()
        record(request.user, "created", "Announcement", item.title, parish=item.parish_context)
        messages.success(request, "Announcement saved." if item.status == Announcement.DRAFT else "Announcement scheduled. It will be published when the scheduled publishing task runs.")
        return redirect("communications:detail", pk=item.pk)
    return render(request, "communications/form.html", {"form": form, "title": "Create announcement"})

@login_required
def announcement_detail(request, pk):
    if has_permission(request.user, "communications.view"):
        item = _announcement(request, pk)
    else:
        notice = get_object_or_404(Notification.objects.select_related("announcement"), announcement_id=pk, recipient=request.user)
        item = notice.announcement
    return render(request, "communications/detail.html", {"announcement": item, "can_manage": can_manage_announcement(request.user, item), "recipient_count": item.notifications.count()})

@login_required
@require("communications.edit")
@modal_form
def announcement_edit(request, pk):
    item = _announcement(request, pk)
    if not can_manage_announcement(request.user, item) or item.status in (Announcement.PUBLISHED, Announcement.ARCHIVED): return forbidden(request)
    form = AnnouncementForm(request.POST or None, instance=item, user=request.user)
    if request.method == "POST" and form.is_valid():
        updated = form.save(commit=False)
        updated.status = Announcement.SCHEDULED if updated.publish_at and updated.publish_at > timezone.now() else Announcement.DRAFT
        updated.save()
        messages.success(request, "Announcement updated.")
        return redirect("communications:detail", pk=item.pk)
    return render(request, "communications/form.html", {"form": form, "title": "Edit announcement"})

@login_required
@require("communications.edit")
@require_POST
def announcement_publish(request, pk):
    item = _announcement(request, pk)
    if not can_manage_announcement(request.user, item) or item.status in (Announcement.PUBLISHED, Announcement.ARCHIVED): return forbidden(request)
    if item.publish_at and item.publish_at > timezone.now():
        messages.error(request, "This announcement is scheduled for a future date.")
    else:
        count = _publish(item)
        record(request.user, "published", "Announcement", item.title, parish=item.parish_context)
        messages.success(request, f"Announcement published to {count} user accounts.")
    return redirect("communications:detail", pk=item.pk)

@login_required
@require("communications.edit")
@require_POST
def announcement_archive(request, pk):
    item = _announcement(request, pk)
    if not can_manage_announcement(request.user, item): return forbidden(request)
    item.status = Announcement.ARCHIVED
    item.save(update_fields=["status", "updated_at"])
    record(request.user, "archived", "Announcement", item.title, parish=item.parish_context)
    messages.success(request, "Announcement archived.")
    return redirect("communications:detail", pk=item.pk)

@login_required
def inbox(request):
    notifications = Notification.objects.filter(recipient=request.user, announcement__status__in=[Announcement.PUBLISHED, Announcement.ARCHIVED]).select_related("announcement").order_by("-delivered_at")
    return render(request, "communications/inbox.html", {"notifications": notifications, "unread_count": notifications.filter(read_at__isnull=True).count()})

@login_required
@require_POST
def notification_read(request, pk):
    notification = get_object_or_404(Notification, pk=pk, recipient=request.user)
    if notification.read_at is None:
        notification.read_at = timezone.now()
        notification.save(update_fields=["read_at"])
    return redirect("communications:inbox")
