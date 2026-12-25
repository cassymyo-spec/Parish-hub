from django import forms
from accounts.forms import StyledMixin
from core.models import Deanery, Diocese, Outstation, Parish
from people.models import Congregant
from .models import GovernanceSettings, LeadershipAppointment, LeadershipCommittee

class LeadershipCommitteeForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = LeadershipCommittee
        fields = ["name", "scope_type", "diocese", "deanery", "parish", "outstation", "term_start", "notes"]
        widgets = {"term_start": forms.DateInput(attrs={"type": "date"}), "notes": forms.Textarea(attrs={"rows": 2})}

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["diocese"].queryset = Diocese.objects.all()
        self.fields["deanery"].queryset = Deanery.objects.select_related("diocese").filter(is_active=True)
        self.fields["parish"].queryset = Parish.objects.select_related("deanery", "diocese").filter(is_active=True)
        self.fields["outstation"].queryset = Outstation.objects.select_related("parish").filter(is_active=True)
        for field in ("diocese", "deanery", "parish", "outstation"):
            self.fields[field].required = False
        if user is not None and not user.is_superuser:
            parish = getattr(user, "parish", None)
            self.fields["scope_type"].choices = [("parish", "Parish"), ("outstation", "Outstation")]
            self.fields["diocese"].queryset = Diocese.objects.none()
            self.fields["deanery"].queryset = Deanery.objects.none()
            self.fields["parish"].queryset = Parish.objects.filter(pk=getattr(parish, "pk", None), is_active=True)
            self.fields["outstation"].queryset = Outstation.objects.filter(parish=parish, is_active=True) if parish else Outstation.objects.none()

    def clean(self):
        data = super().clean()
        scope = data.get("scope_type")
        selected = [data.get(x) for x in ("diocese", "deanery", "parish", "outstation")]
        if scope and (not data.get(scope) or sum(bool(x) for x in selected) != 1):
            self.add_error(scope, "Select only the matching organisational level.")
        elif scope and LeadershipCommittee.objects.filter(status=LeadershipCommittee.ACTIVE, **{scope: data[scope]}).exists():
            self.add_error(scope, "There is already an active committee here. Mark its term completed first.")
        return data

class LeadershipCommitteeUpdateForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = LeadershipCommittee
        fields = ["name", "notes"]
        widgets = {"notes": forms.Textarea(attrs={"rows": 2})}


class LeadershipAppointmentForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = LeadershipAppointment
        fields = ["congregant", "position", "appointed_on", "notes"]
        widgets = {"appointed_on": forms.DateInput(attrs={"type": "date"})}

    def __init__(self, *args, committee, **kwargs):
        super().__init__(*args, **kwargs)
        self.committee = committee
        self.instance.committee = committee
        qs = Congregant.objects.filter(status="active")
        if committee.scope_type == "diocese":
            qs = qs.filter(parish__diocese=committee.diocese)
        elif committee.scope_type == "deanery":
            qs = qs.filter(parish__deanery=committee.deanery)
        elif committee.scope_type == "parish":
            qs = qs.filter(parish=committee.parish)
        else:
            qs = qs.filter(outstation=committee.outstation)
        self.fields["congregant"].queryset = qs.select_related("parish", "outstation")

    def clean(self):
        data = super().clean()
        person = data.get("congregant")
        if person and LeadershipAppointment.objects.filter(committee=self.committee, congregant=person).exists():
            raise forms.ValidationError("This person is already appointed to this committee.")
        position = data.get("position")
        if position and position != LeadershipAppointment.MEMBER and LeadershipAppointment.objects.filter(committee=self.committee, position=position).exists():
            self.add_error("position", "Someone already holds this position on the committee.")
        return data

class GovernanceSettingsForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = GovernanceSettings
        fields = ["tenure_years"]
        labels = {"tenure_years": "Standard leadership tenure (years)"}
        help_texts = {"tenure_years": "Default duration applied to newly created committees. Existing terms are not changed."}

    def clean_tenure_years(self):
        value = self.cleaned_data["tenure_years"]
        if not 1 <= value <= 12:
            raise forms.ValidationError("Choose a tenure between 1 and 12 years.")
        return value
