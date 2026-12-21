from datetime import date

from django import forms
from django.core.exceptions import ValidationError

from accounts.forms import StyledMixin
from core.crud import DateInput, ScopedForm

from .models import Congregant, Family, Section

PHONE = forms.TextInput(attrs={"type": "tel", "inputmode": "tel", "placeholder": "+263 77 123 4567", "autocomplete": "off"})


def not_future(value, message="Date of birth cannot be in the future."):
    if value and value > date.today():
        raise ValidationError(message)
    return value


class SectionForm(ScopedForm):
    class Meta:
        model = Section
        fields = ["name", "outstation", "leader_name"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.limit_outstations()
        self.radio("outstation", "Main church")

    def clean_name(self):
        name = self.cleaned_data["name"].strip()
        dupes = Section.objects.filter(parish=self.parish, name__iexact=name).exclude(pk=self.instance.pk)
        if dupes.exists():
            raise forms.ValidationError("A section with this name already exists.")
        return name


class SectionPickForm(ScopedForm):
    """Base for forms with outstation and section chips, where a new section can be typed in place."""

    new_section_name = forms.CharField(
        required=False, max_length=120, label="Section name", widget=forms.TextInput(attrs={"placeholder": "St Anne"})
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.created = []
        self._new_section = None
        self.limit_outstations()
        self.radio("outstation", "Main church")
        section = self.fields["section"]
        section.queryset = Section.objects.filter(parish=self.parish)
        section.required = False
        self.radio("section", "No section")
        from access_control.policies import has_permission
        if self.user and has_permission(self.user, "families.create"):
            section.add_field = "new_section_name"
            section.add_label = "section"
        else:
            del self.fields["new_section_name"]

    def clean(self):
        data = super().clean()
        name = (data.get("new_section_name") or "").strip()
        if name:
            existing = Section.objects.filter(parish=self.parish, name__iexact=name).first()
            if existing:
                data["section"] = existing
            else:
                self._new_section = name
        return data

    def save(self, commit=True):
        instance = super().save(commit=False)
        if self._new_section:
            section = Section.objects.create(parish=self.parish, name=self._new_section, outstation=instance.outstation)
            instance.section = section
            self.created.append(("Section", section.name))
        if commit:
            instance.save()
            self.save_m2m()
        return instance


class FamilyForm(SectionPickForm):
    class Meta:
        model = Family
        fields = ["name", "outstation", "section", "address", "phone"]
        widgets = {"phone": PHONE}
        help_texts = {"name": "Usually the surname, for example Moyo. Members use it as their surname unless you change it."}
        labels = {"name": "Family name (surname)", "phone": "Household phone"}


class CongregantForm(SectionPickForm):
    class Meta:
        model = Congregant
        fields = [
            "first_name", "last_name", "gender", "date_of_birth", "phone", "email", "national_id",
            "occupation", "address", "outstation", "section", "family", "relationship", "status",
        ]
        widgets = {"date_of_birth": DateInput(), "phone": PHONE}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["family"].queryset = Family.objects.filter(parish=self.parish)
        self.fields["family"].empty_label = "No family yet"
        for name, choices in (("gender", Congregant.GENDERS), ("relationship", Congregant.RELATIONSHIPS), ("status", Congregant.STATUSES)):
            self.fields[name].choices = choices
            self.fields[name].required = name == "status"
            self.radio(name)

    def clean_date_of_birth(self):
        return not_future(self.cleaned_data.get("date_of_birth"))

    def clean(self):
        data = super().clean()
        family = data.get("family")
        if family and data.get("relationship") == Congregant.HEAD:
            others = family.members.filter(relationship=Congregant.HEAD).exclude(pk=self.instance.pk)
            if others.exists():
                self.add_error("relationship", f"{others.first().full_name} is already head of this family.")
        return data


class MemberForm(StyledMixin, forms.ModelForm):
    """One household member inside the family form. Becomes a congregant when saved."""

    class Meta:
        model = Congregant
        fields = ["first_name", "last_name", "gender", "date_of_birth", "phone", "relationship"]
        widgets = {"date_of_birth": DateInput(), "phone": PHONE}
        labels = {"last_name": "Surname", "date_of_birth": "Date of birth"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["last_name"].required = False
        for name, choices in (("gender", Congregant.GENDERS), ("relationship", Congregant.RELATIONSHIPS)):
            field = self.fields[name]
            field.choices = choices
            field.required = False
            field.widget = forms.RadioSelect()
            field.widget.choices = choices

    def has_changed(self):
        # A freshly added card with only a role ticked counts as empty and is skipped.
        if not self.instance._state.adding:
            return True
        typed = ("first_name", "last_name", "phone", "date_of_birth")
        return any((self.data.get(f"{self.prefix}-{key}") or "").strip() for key in typed)

    def clean_date_of_birth(self):
        return not_future(self.cleaned_data.get("date_of_birth"))


class BaseMemberFormSet(forms.BaseModelFormSet):
    def clean(self):
        super().clean()
        heads = 0
        for form in self.forms:
            if self._should_delete_form(form) or not form.has_changed():
                continue
            if getattr(form, "cleaned_data", {}).get("relationship") == Congregant.HEAD:
                heads += 1
        if heads > 1:
            raise ValidationError("A family can only have one head. Change one of the members to Spouse, Child or Relative.")


def member_formset(extra):
    return forms.modelformset_factory(Congregant, form=MemberForm, formset=BaseMemberFormSet, extra=extra, can_delete=True)
