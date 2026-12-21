from django import forms
from core.models import Diocese, Deanery, Parish, Outstation
from .models import Document, DocumentVersion

class StyledMixin:
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs["class"] = (field.widget.attrs.get("class", "") + " form-control").strip()

class DocumentForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = Document
        fields = ["title", "reference_number", "category", "description", "scope_type", "diocese", "deanery", "parish", "outstation", "effective_date", "review_date"]
        widgets = {"description": forms.Textarea(attrs={"rows": 3}), "effective_date": forms.DateInput(attrs={"type": "date"}), "review_date": forms.DateInput(attrs={"type": "date"})}

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["diocese"].queryset = Diocese.objects.none()
        self.fields["deanery"].queryset = Deanery.objects.none()
        self.fields["parish"].queryset = Parish.objects.none()
        self.fields["outstation"].queryset = Outstation.objects.none()
        if user.is_superuser:
            self.fields["diocese"].queryset = Diocese.objects.all()
            self.fields["deanery"].queryset = Deanery.objects.all()
            self.fields["parish"].queryset = Parish.objects.all()
            self.fields["outstation"].queryset = Outstation.objects.all()
        else:
            parish = getattr(user, "parish", None)
            station_ids = list(getattr(user, "outstation_ids", []))
            location_restricted = bool(station_ids or user.main_church_access) and not user.is_parish_admin
            choices = []
            if not location_restricted or user.main_church_access:
                choices.append((Document.PARISH, "Parish"))
            if not location_restricted or station_ids:
                choices.append((Document.OUTSTATION, "Outstation"))
            self.fields["scope_type"].choices = choices
            self.fields["parish"].queryset = Parish.objects.filter(pk=getattr(parish, "pk", None))
            stations = Outstation.objects.filter(parish=parish) if parish else Outstation.objects.none()
            if station_ids and not user.is_parish_admin:
                stations = stations.filter(pk__in=station_ids)
            elif location_restricted:
                stations = Outstation.objects.none()
            self.fields["outstation"].queryset = stations
            self.fields["parish"].initial = parish
            self.fields["scope_type"].initial = choices[0][0] if choices else Document.PARISH
        if self.instance and self.instance.pk:
            for name in ("scope_type", "diocese", "deanery", "parish", "outstation"):
                self.fields[name].disabled = True

    def clean(self):
        data = super().clean()
        scope = data.get("scope_type")
        for field in ("diocese", "deanery", "parish", "outstation"):
            if field != scope:
                data[field] = None
        return data

class DocumentVersionForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = DocumentVersion
        fields = ["file", "change_summary"]
        widgets = {"change_summary": forms.TextInput(attrs={"placeholder": "What changed in this version?"})}
