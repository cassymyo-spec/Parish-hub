from django import forms

from core.crud import DateInput, ScopedForm

from .models import Congregant, Family, Section


class SectionForm(ScopedForm):
    class Meta:
        model = Section
        fields = ["name", "outstation", "leader_name"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.limit_outstations()

    def clean_name(self):
        name = self.cleaned_data["name"].strip()
        dupes = Section.objects.filter(parish=self.parish, name__iexact=name).exclude(pk=self.instance.pk)
        if dupes.exists():
            raise forms.ValidationError("A section with this name already exists.")
        return name


class FamilyForm(ScopedForm):
    class Meta:
        model = Family
        fields = ["name", "outstation", "section", "address", "phone"]
        help_texts = {"name": "Usually the surname, for example Moyo."}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.limit_outstations()
        self.fields["section"].queryset = Section.objects.filter(parish=self.parish)
        self.fields["section"].empty_label = "No section"


class CongregantForm(ScopedForm):
    class Meta:
        model = Congregant
        fields = [
            "first_name", "last_name", "gender", "date_of_birth", "phone", "email", "national_id",
            "occupation", "address", "outstation", "section", "family", "relationship", "status",
        ]
        widgets = {"date_of_birth": DateInput()}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.limit_outstations()
        self.fields["section"].queryset = Section.objects.filter(parish=self.parish)
        self.fields["section"].empty_label = "No section"
        self.fields["family"].queryset = Family.objects.filter(parish=self.parish)
        self.fields["family"].empty_label = "No family yet"
        self.fields["gender"].choices = [("", "Not set")] + list(Congregant.GENDERS)
        self.fields["relationship"].choices = [("", "Not set")] + list(Congregant.RELATIONSHIPS)

    def clean_date_of_birth(self):
        dob = self.cleaned_data.get("date_of_birth")
        from datetime import date

        if dob and dob > date.today():
            raise forms.ValidationError("Date of birth cannot be in the future.")
        return dob

    def clean(self):
        data = super().clean()
        family = data.get("family")
        if family and data.get("relationship") == Congregant.HEAD:
            others = family.members.filter(relationship=Congregant.HEAD).exclude(pk=self.instance.pk)
            if others.exists():
                self.add_error("relationship", f"{others.first().full_name} is already head of this family.")
        return data
