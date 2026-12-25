from django import forms
from accounts.forms import StyledMixin
from core.models import Diocese, Deanery, Parish, Outstation
from people.models import Congregant
from .models import Meeting, MeetingAgendaItem, MeetingAttendance, MeetingMinutes, Resolution, ActionItem


class MeetingForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = Meeting
        fields = ["title", "meeting_type", "scope_type", "diocese", "deanery", "parish", "outstation", "starts_at", "ends_at", "venue", "description"]
        widgets = {"starts_at": forms.DateTimeInput(attrs={"type":"datetime-local"}, format="%Y-%m-%dT%H:%M"), "ends_at": forms.DateTimeInput(attrs={"type":"datetime-local"}, format="%Y-%m-%dT%H:%M"), "description": forms.Textarea(attrs={"rows":3})}
    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["diocese"].queryset = Diocese.objects.all()
        self.fields["deanery"].queryset = Deanery.objects.select_related("diocese").all()
        self.fields["parish"].queryset = Parish.objects.all()
        self.fields["outstation"].queryset = Outstation.objects.select_related("parish").all()
        if not user.is_superuser:
            parish = getattr(user, "parish", None)
            station_ids = list(getattr(user, "outstation_ids", []))
            location_restricted = bool(station_ids or getattr(user, "main_church_access", False)) and not user.is_parish_admin
            choices = []
            if not location_restricted or getattr(user, "main_church_access", False):
                choices.append((Meeting.PARISH, "Parish"))
            if not location_restricted or station_ids:
                choices.append((Meeting.OUTSTATION, "Outstation"))
            self.fields["scope_type"].choices = choices
            self.fields["diocese"].queryset = Diocese.objects.none()
            self.fields["deanery"].queryset = Deanery.objects.none()
            self.fields["parish"].queryset = Parish.objects.filter(pk=getattr(parish,"pk",None))
            station_qs = Outstation.objects.filter(parish=parish) if parish else Outstation.objects.none()
            if station_ids and not user.is_parish_admin:
                station_qs = station_qs.filter(pk__in=station_ids)
            elif location_restricted:
                station_qs = Outstation.objects.none()
            self.fields["outstation"].queryset = station_qs
            self.fields["parish"].initial = parish
            self.fields["scope_type"].initial = choices[0][0] if choices else Meeting.PARISH
        if not self.instance._state.adding:
            for name in ("scope_type", "diocese", "deanery", "parish", "outstation"):
                self.fields[name].disabled = True
        self.fields["starts_at"].input_formats = ["%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M"]
        self.fields["ends_at"].input_formats = ["%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M"]

    def clean(self):
        cleaned = super().clean()
        scope = cleaned.get("scope_type")
        if scope == Meeting.PARISH:
            cleaned["diocese"] = cleaned["deanery"] = cleaned["outstation"] = None
        elif scope == Meeting.OUTSTATION:
            cleaned["diocese"] = cleaned["deanery"] = cleaned["parish"] = None
        elif scope == Meeting.DEANERY:
            cleaned["diocese"] = cleaned["parish"] = cleaned["outstation"] = None
        elif scope == Meeting.DIOCESE:
            cleaned["deanery"] = cleaned["parish"] = cleaned["outstation"] = None
        return cleaned


class MeetingChildMixin(StyledMixin):
    """Model validation needs the meeting, which is not a form field."""

    unique_field = unique_message = None

    def __init__(self, *args, meeting, **kwargs):
        kwargs.setdefault("auto_id", f"id_{type(self).__name__.lower()}_%s")
        super().__init__(*args, **kwargs)
        self.instance.meeting = meeting

    def clean(self):
        data = super().clean()
        value = data.get(self.unique_field) if self.unique_field else None
        if value and type(self.instance).objects.filter(meeting=self.instance.meeting, **{self.unique_field: value}).exists():
            self.add_error(self.unique_field, self.unique_message)
        return data


class AgendaForm(MeetingChildMixin, forms.ModelForm):
    class Meta:
        model = MeetingAgendaItem
        fields = ["title", "notes", "presenter"]
        widgets = {"notes": forms.Textarea(attrs={"rows":2})}
    def __init__(self, *args, meeting, **kwargs):
        super().__init__(*args, meeting=meeting, **kwargs)
        self.fields["presenter"].queryset = eligible_congregants(meeting)

def eligible_congregants(meeting):
    qs = Congregant.objects.filter(status="active")
    if meeting.scope_type == Meeting.PARISH: return qs.filter(parish_id=meeting.parish_id)
    if meeting.scope_type == Meeting.OUTSTATION: return qs.filter(outstation_id=meeting.outstation_id)
    if meeting.scope_type == Meeting.DEANERY: return qs.filter(parish__deanery_id=meeting.deanery_id)
    return qs.filter(parish__diocese_id=meeting.diocese_id)

class AttendanceForm(MeetingChildMixin, forms.ModelForm):
    unique_field, unique_message = "congregant", "Attendance is already recorded for this person."
    class Meta:
        model = MeetingAttendance
        fields = ["congregant", "status", "notes"]
    def __init__(self, *args, meeting, **kwargs):
        super().__init__(*args, meeting=meeting, **kwargs)
        self.fields["congregant"].queryset = eligible_congregants(meeting).select_related("parish")

class MinutesForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = MeetingMinutes
        fields = ["opening_prayer", "proceedings", "closing_prayer"]
        widgets = {f: forms.Textarea(attrs={"rows":5}) for f in ("opening_prayer","proceedings","closing_prayer")}

class ResolutionForm(MeetingChildMixin, forms.ModelForm):
    unique_field, unique_message = "reference", "This meeting already has a resolution with that reference."
    class Meta:
        model = Resolution
        fields = ["reference", "title", "decision", "proposed_by", "outcome"]
        widgets = {"decision": forms.Textarea(attrs={"rows":3})}
    def __init__(self, *args, meeting, **kwargs):
        super().__init__(*args, meeting=meeting, **kwargs)
        self.fields["proposed_by"].queryset = eligible_congregants(meeting)

class ActionForm(MeetingChildMixin, forms.ModelForm):
    class Meta:
        model = ActionItem
        fields = ["resolution", "title", "description", "assignee", "due_date", "status"]
        widgets = {"due_date": forms.DateInput(attrs={"type":"date"}), "description": forms.Textarea(attrs={"rows":2})}
    def __init__(self, *args, meeting, **kwargs):
        super().__init__(*args, meeting=meeting, **kwargs)
        self.fields["resolution"].queryset = meeting.resolutions.all()
        self.fields["assignee"].queryset = eligible_congregants(meeting)
