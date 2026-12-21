from django import forms
from core.models import Diocese, Deanery, Parish, Outstation
from meetings.models import Meeting
from records.models import Document
from .models import Announcement

class StyledMixin:
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs["class"] = (field.widget.attrs.get("class", "") + " form-control").strip()

class AnnouncementForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = Announcement
        fields = ["title", "category", "body", "scope_type", "diocese", "deanery", "parish", "outstation", "meeting", "document", "send_email", "publish_at"]
        widgets = {"body": forms.Textarea(attrs={"rows": 7}), "publish_at": forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M")}
    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        for f in ("diocese", "deanery", "parish", "outstation", "meeting", "document"):
            self.fields[f].queryset = self.fields[f].queryset.none()
        if user.is_superuser:
            self.fields["diocese"].queryset = Diocese.objects.all()
            self.fields["deanery"].queryset = Deanery.objects.all()
            self.fields["parish"].queryset = Parish.objects.all()
            self.fields["outstation"].queryset = Outstation.objects.select_related("parish")
            self.fields["meeting"].queryset = Meeting.objects.all()
            self.fields["document"].queryset = Document.objects.all()
        else:
            parish = getattr(user, "parish", None)
            stations = list(getattr(user, "outstation_ids", []))
            restricted = bool(stations or user.main_church_access) and not user.is_parish_admin
            choices = []
            if not restricted or user.main_church_access: choices.append((Announcement.PARISH, "Parish"))
            if not restricted or stations: choices.append((Announcement.OUTSTATION, "Outstation"))
            self.fields["scope_type"].choices = choices
            self.fields["parish"].queryset = Parish.objects.filter(pk=getattr(parish, "pk", None))
            self.fields["outstation"].queryset = Outstation.objects.filter(parish=parish, pk__in=stations if restricted else Outstation.objects.filter(parish=parish).values("pk")) if parish else Outstation.objects.none()
            self.fields["meeting"].queryset = Meeting.objects.filter(parish=parish) | Meeting.objects.filter(outstation__parish=parish)
            self.fields["document"].queryset = Document.objects.filter(parish=parish) | Document.objects.filter(outstation__parish=parish)
            self.fields["scope_type"].initial = choices[0][0] if choices else Announcement.PARISH
            self.fields["parish"].initial = parish
        self.fields["publish_at"].input_formats = ["%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M"]
        if self.instance and self.instance.pk:
            for name in ("scope_type", "diocese", "deanery", "parish", "outstation"):
                self.fields[name].disabled = True
    def clean(self):
        data = super().clean()
        scope = data.get("scope_type")
        for field in ("diocese", "deanery", "parish", "outstation"):
            if field != scope: data[field] = None
        return data
