from core.modal import modal_form
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from accounts.permissions import forbidden, require
from accounts.services import record
from access_control.policies import accessible_parishes, has_permission
from core.models import Deanery, Diocese, Outstation, Parish
from .forms import LeadershipAppointmentForm, LeadershipCommitteeForm, LeadershipCommitteeUpdateForm
from .models import GovernanceSettings, LeadershipAppointment, LeadershipCommittee


def committee_scope_filter(user):
    if user.is_superuser:
        return Q()
    from access_control.policies import permission_codes_for
    parishes = accessible_parishes(user)
    visible_ids = [parish.pk for parish in parishes if "governance.view" in permission_codes_for(user, parish)]
    parishes = Parish.objects.filter(pk__in=visible_ids)
    dioceses = Diocese.objects.filter(pk__in=parishes.values("diocese_id"))
    deaneries = Deanery.objects.filter(pk__in=parishes.values("deanery_id"))
    stations = Outstation.objects.filter(parish__in=parishes)
    return (Q(scope_type="diocese", diocese__in=dioceses)
            | Q(scope_type="deanery", deanery__in=deaneries)
            | Q(scope_type="parish", parish__in=parishes)
            | Q(scope_type="outstation", outstation__in=stations))


@login_required
@require("governance.view")
def committee_list(request):
    committees = LeadershipCommittee.objects.filter(committee_scope_filter(request.user)).prefetch_related("appointments__congregant")
    return render(request, "governance/list.html", {"committees": committees, "tenure": GovernanceSettings.load(), "can_create": has_permission(request.user, "governance.create"), "can_delete": has_permission(request.user, "governance.delete"), "can_edit": has_permission(request.user, "governance.edit")})


@login_required
@require("governance.create")
@modal_form
def committee_create(request):
    form = LeadershipCommitteeForm(request.POST or None, user=request.user)
    if request.method == "POST" and form.is_valid():
        committee = form.save(commit=False)
        if not request.user.is_superuser:
            # Parish-level users may create parish/outstation committees only in their active parish.
            parish = getattr(request.user, "parish", None)
            if committee.scope_type == "parish":
                allowed = bool(parish and committee.parish_id == parish.pk)
            elif committee.scope_type == "outstation":
                allowed = bool(parish and committee.outstation.parish_id == parish.pk)
            else:
                allowed = False
            if not allowed:
                return forbidden(request)
        committee.tenure_years = GovernanceSettings.load().tenure_years
        committee.save()
        record(request.user, "created", "Leadership committee", committee.name, parish=committee.parish or (committee.outstation.parish if committee.outstation_id else None))
        messages.success(request, "Leadership committee created.")
        return redirect("governance:list")
    return render(request, "governance/committee_form.html", {"form": form, "title": "Create leadership committee"})



def _can_manage_committee(user, committee):
    if user.is_superuser:
        return True
    parish = getattr(user, "parish", None)
    if parish is None:
        return False
    if committee.scope_type == "parish":
        return committee.parish_id == parish.pk
    if committee.scope_type == "outstation":
        return committee.outstation.parish_id == parish.pk
    return False


@login_required
@require("governance.edit")
@modal_form
def committee_edit(request, pk):
    committee = get_object_or_404(LeadershipCommittee.objects.filter(committee_scope_filter(request.user)), pk=pk)
    if not _can_manage_committee(request.user, committee):
        return forbidden(request)
    if committee.status != LeadershipCommittee.ACTIVE:
        messages.error(request, "Completed committees cannot be edited.")
        return redirect("governance:list")
    form = LeadershipCommitteeUpdateForm(request.POST or None, instance=committee)
    if request.method == "POST" and form.is_valid():
        form.save()
        record(request.user, "updated", "Leadership committee", committee.name, parish=committee.parish or (committee.outstation.parish if committee.outstation_id else None))
        messages.success(request, "Leadership committee updated.")
        return redirect("governance:list")
    return render(request, "governance/committee_form.html", {"form": form, "title": "Edit leadership committee", "submit_label": "Save changes"})


@login_required
@require("governance.edit")
def committee_complete(request, pk):
    if request.method != "POST":
        return forbidden(request)
    committee = get_object_or_404(LeadershipCommittee.objects.filter(committee_scope_filter(request.user)), pk=pk)
    if not _can_manage_committee(request.user, committee):
        return forbidden(request)
    if committee.status == LeadershipCommittee.ACTIVE:
        committee.status = LeadershipCommittee.COMPLETED
        committee.completed_on = timezone.localdate()
        committee.save(update_fields=["status", "completed_on", "updated_at"])
        record(request.user, "completed", "Leadership committee", committee.name, parish=committee.parish or (committee.outstation.parish if committee.outstation_id else None))
        messages.success(request, "Committee term marked as completed. You can now create its successor.")
    return redirect("governance:list")


@login_required
@require("governance.create")
@modal_form
def appointment_create(request, pk):
    committee = get_object_or_404(LeadershipCommittee.objects.filter(committee_scope_filter(request.user)), pk=pk)
    if not _can_manage_committee(request.user, committee):
        return forbidden(request)
    if committee.status != LeadershipCommittee.ACTIVE:
        messages.error(request, "Appointments cannot be added to a completed committee.")
        return redirect("governance:list")
    form = LeadershipAppointmentForm(request.POST or None, committee=committee)
    if request.method == "POST" and form.is_valid():
        appointment = form.save(commit=False)
        appointment.committee = committee
        try:
            appointment.save()
        except ValidationError as exc:
            if hasattr(exc, "message_dict"):
                for field, messages_ in exc.message_dict.items():
                    form.add_error(field if field in form.fields else None, messages_)
            else:
                form.add_error(None, exc.messages)
        else:
            log_parish = committee.parish or (committee.outstation.parish if committee.outstation_id else None)
            record(request.user, "created", "Leadership appointment", f"{appointment.congregant} — {appointment.get_position_display()}", parish=log_parish)
            messages.success(request, "Leadership appointment added.")
            return redirect("governance:list")
    return render(request, "governance/appointment_form.html", {"form": form, "committee": committee, "title": "Add appointment", "subtitle": committee.name, "submit_label": "Save appointment"})


@login_required
@require("governance.delete")
def appointment_delete(request, pk):
    appointment = get_object_or_404(LeadershipAppointment.objects.select_related("committee", "committee__parish", "committee__outstation__parish").filter(committee__in=LeadershipCommittee.objects.filter(committee_scope_filter(request.user))), pk=pk)
    committee = appointment.committee
    if not request.user.is_superuser:
        parish = getattr(request.user, "parish", None)
        scope_parish = committee.parish or (committee.outstation.parish if committee.outstation_id else None)
        if not parish or not scope_parish or parish.pk != scope_parish.pk:
            return forbidden(request)
    if request.method != "POST":
        return forbidden(request)
    if committee.status != LeadershipCommittee.ACTIVE:
        messages.error(request, "Appointments in completed committees are preserved as historical records.")
        return redirect("governance:list")
    label = f"{appointment.congregant} — {appointment.get_position_display()}"
    appointment.delete()
    log_parish = committee.parish or (committee.outstation.parish if committee.outstation_id else None)
    record(request.user, "deleted", "Leadership appointment", label, parish=log_parish)
    messages.success(request, "Leadership appointment removed.")
    return redirect("governance:list")
