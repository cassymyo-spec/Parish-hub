from core.modal import modal_form
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from accounts.permissions import forbidden, require
from accounts.services import record
from access_control.policies import accessible_parishes, has_permission, permission_codes_for
from core.models import Parish
from core.crud import location_q
from .forms import MeetingForm, AgendaForm, AttendanceForm, MinutesForm, ResolutionForm, ActionForm
from .models import Meeting, MeetingAgendaItem, MeetingAttendance, MeetingMinutes, MeetingMinutesRevision, Resolution, ActionItem


def meeting_scope_filter(user):
    if user.is_superuser: return Q()
    accessible = accessible_parishes(user)
    permitted_ids = [p.pk for p in accessible if "meetings.view" in permission_codes_for(user, p)]
    parishes = Parish.objects.filter(pk__in=permitted_ids)
    station_scope = Q(scope_type=Meeting.OUTSTATION, outstation__parish__in=parishes)
    station_filter = location_q(user, "outstation")
    if station_filter is not None:
        station_scope &= station_filter
    return (Q(scope_type=Meeting.DIOCESE, diocese_id__in=parishes.values("diocese_id")) |
            Q(scope_type=Meeting.DEANERY, deanery_id__in=parishes.values("deanery_id")) |
            Q(scope_type=Meeting.PARISH, parish__in=parishes) | station_scope)

def can_manage_meeting(user, meeting):
    if user.is_superuser: return True
    parish = getattr(user, "parish", None)
    if not parish: return False
    if meeting.scope_type == Meeting.PARISH:
        location_restricted = bool(user.outstation_ids or user.main_church_access) and not user.is_parish_admin
        return meeting.parish_id == parish.pk and (user.is_parish_admin or user.main_church_access or not location_restricted)
    if meeting.scope_type == Meeting.OUTSTATION:
        location_restricted = bool(user.outstation_ids or user.main_church_access) and not user.is_parish_admin
        station_allowed = not location_restricted or meeting.outstation_id in user.outstation_ids
        return meeting.outstation.parish_id == parish.pk and station_allowed
    return False

def _meeting(request, pk):
    return get_object_or_404(Meeting.objects.filter(meeting_scope_filter(request.user)).select_related("diocese","deanery","parish","outstation","organizer"), pk=pk)

@login_required
@require("meetings.view")
def meeting_list(request):
    meetings = Meeting.objects.filter(meeting_scope_filter(request.user)).select_related("diocese","deanery","parish","outstation")
    return render(request, "meetings/list.html", {"meetings": meetings, "can_create": has_permission(request.user,"meetings.create")})

@login_required
@require("meetings.create")
@modal_form
def meeting_create(request):
    form = MeetingForm(request.POST or None, user=request.user)
    if request.method == "POST" and form.is_valid():
        meeting = form.save(commit=False)
        meeting.organizer = request.user
        if not request.user.is_superuser:
            parish = getattr(request.user,"parish",None)
            allowed = can_manage_meeting(request.user, meeting)
            if not allowed: return forbidden(request)
        meeting.save()
        record(request.user,"created","Meeting",meeting.title,parish=meeting.parish_context)
        messages.success(request,"Meeting created.")
        return redirect("meetings:detail", pk=meeting.pk)
    return render(request,"meetings/form.html",{"form":form,"title":"Schedule a meeting"})

@login_required
@require("meetings.edit")
@modal_form
def meeting_edit(request, pk):
    meeting = _meeting(request, pk)
    if not can_manage_meeting(request.user, meeting):
        return forbidden(request)
    if meeting.status in (Meeting.COMPLETED, Meeting.CANCELLED):
        messages.error(request, "Completed or cancelled meetings cannot be edited.")
        return redirect("meetings:detail", pk=meeting.pk)
    form = MeetingForm(request.POST or None, instance=meeting, user=request.user)
    if request.method == "POST" and form.is_valid():
        updated = form.save(commit=False)
        updated.organizer = meeting.organizer
        updated.save()
        record(request.user, "updated", "Meeting", updated.title, parish=updated.parish_context)
        messages.success(request, "Meeting updated.")
        return redirect("meetings:detail", pk=meeting.pk)
    return render(request, "meetings/form.html", {"form": form, "title": "Edit meeting", "meeting": meeting})


@login_required
@require("meetings.view")
def meeting_detail(request, pk):
    meeting = _meeting(request,pk)
    can_manage = can_manage_meeting(request.user,meeting) and has_permission(request.user,"meetings.edit")
    return render(request,"meetings/detail.html",{"meeting":meeting,"can_manage":can_manage,"agenda_form":AgendaForm(meeting=meeting),"attendance_form":AttendanceForm(meeting=meeting),"minutes_form":MinutesForm(instance=getattr(meeting,"minutes",None)),"resolution_form":ResolutionForm(meeting=meeting),"action_form":ActionForm(meeting=meeting)})

def _editable(request, pk):
    meeting = _meeting(request,pk)
    if not can_manage_meeting(request.user,meeting) or not has_permission(request.user,"meetings.edit"):
        return meeting, False
    return meeting, True

def _add_child(request, pk, Form, Model, related_name, success):
    meeting, allowed = _editable(request,pk)
    if not allowed: return forbidden(request)
    if meeting.status == Meeting.CANCELLED:
        messages.error(request, "Cancelled meetings cannot be changed.")
        return redirect("meetings:detail", pk=meeting.pk)
    form = Form(request.POST or None, meeting=meeting)
    if request.method == "POST" and form.is_valid():
        obj = form.save(commit=False); obj.meeting = meeting
        if Model is MeetingAgendaItem:
            obj.order = (meeting.agenda_items.order_by("-order").values_list("order",flat=True).first() or 0) + 1
        obj.save()
        record(request.user,"created",Model.__name__,str(getattr(obj,"title",obj)),parish=meeting.parish_context)
        messages.success(request,success)
    else:
        reason = next((errors[0] for errors in form.errors.values()), "Please correct the form and try again.")
        messages.error(request, reason)
    return redirect("meetings:detail",pk=meeting.pk)

@login_required
@require("meetings.edit")
def agenda_add(request,pk): return _add_child(request,pk,AgendaForm,MeetingAgendaItem,"agenda_items","Agenda item added.")
@login_required
@require("meetings.edit")
def attendance_add(request,pk): return _add_child(request,pk,AttendanceForm,MeetingAttendance,"attendance","Attendance recorded.")
@login_required
@require("meetings.edit")
def resolution_add(request,pk): return _add_child(request,pk,ResolutionForm,Resolution,"resolutions","Resolution recorded.")
@login_required
@require("meetings.edit")
def action_add(request,pk): return _add_child(request,pk,ActionForm,ActionItem,"action_items","Action item saved.")

@login_required
@require("meetings.edit")
def minutes_save(request,pk):
    meeting, allowed = _editable(request,pk)
    if not allowed: return forbidden(request)
    instance = getattr(meeting,"minutes",None)
    form = MinutesForm(request.POST or None,instance=instance)
    if request.method == "POST" and form.is_valid():
        minutes = form.save(commit=False); minutes.meeting=meeting; minutes.prepared_by=request.user
        minutes.version = (instance.version + 1) if instance else 1
        minutes.approved_by = None; minutes.approved_at = None
        with transaction.atomic():
            minutes.save()
            MeetingMinutesRevision.objects.create(
                meeting=meeting, version=minutes.version, opening_prayer=minutes.opening_prayer,
                proceedings=minutes.proceedings, closing_prayer=minutes.closing_prayer, created_by=request.user,
            )
        record(request.user,"updated","Meeting minutes",meeting.title,parish=meeting.parish_context)
        messages.success(request,"Minutes saved as version %s." % minutes.version)
    else: messages.error(request,"Please correct the minutes form and try again.")
    return redirect("meetings:detail",pk=meeting.pk)

@login_required
@require("meetings.edit")
def meeting_status(request,pk,status):
    meeting, allowed = _editable(request,pk)
    if not allowed or request.method != "POST": return forbidden(request)
    if status not in (Meeting.COMPLETED,Meeting.CANCELLED): return forbidden(request)
    meeting.status=status; meeting.save(update_fields=["status","updated_at"])
    record(request.user,"updated","Meeting status",f"{meeting.title}: {status}",parish=meeting.parish_context)
    messages.success(request,"Meeting status updated.")
    return redirect("meetings:detail",pk=meeting.pk)

@login_required
@require("meetings.edit")
def action_status(request,pk,status):
    action = get_object_or_404(ActionItem.objects.select_related("meeting","meeting__parish","meeting__outstation__parish").filter(meeting__in=Meeting.objects.filter(meeting_scope_filter(request.user))),pk=pk)
    meeting=action.meeting
    if request.method != "POST" or not can_manage_meeting(request.user,meeting): return forbidden(request)
    if status not in dict(ActionItem.STATUS_CHOICES): return forbidden(request)
    action.status=status; action.completed_at=timezone.now() if status==ActionItem.COMPLETED else None
    action.save(update_fields=["status","completed_at","updated_at"])
    record(request.user,"updated","Meeting action item",action.title,parish=meeting.parish_context)
    messages.success(request,"Action item updated.")
    return redirect("meetings:detail",pk=meeting.pk)
