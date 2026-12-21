from datetime import date

from django import forms
from django.core.exceptions import ValidationError
from django.urls import reverse

from core.crud import DateInput, ScopedForm
from core.widgets import FileUploadInput, LookupSelect
from people.views import congregant_qs

from .models import Baptism, Confirmation, FirstCommunion, Marriage, Ordination


class PersonChoice(forms.ModelChoiceField):
    def label_from_instance(self, c):
        return c.choice_label


def people_field(label, queryset, scope, help_text="Linked to Congregants. Not listed? Add the person under Congregants first.", required=True):
    widget = LookupSelect(
        attrs={"class": "input"},
        lookup_url=reverse("people:congregant_lookup"),
        scope=scope,
        placeholder="Search congregants…",
    )
    return PersonChoice(
        queryset=queryset, label=label, required=required, empty_label="Choose a person",
        help_text=help_text, widget=widget,
    )


class SacramentForm(ScopedForm):
    KIND = ""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        field = self.fields.get("certificate_file")
        if field is not None and self.instance and self.instance.pk and self.instance.certificate_file:
            field.widget.current_url = reverse("sacraments:certificate_file", args=[self.KIND, self.instance.pk])

    def not_future(self, value):
        if value and value > date.today():
            raise forms.ValidationError("The date cannot be in the future.")
        return value

    def clean_date(self):
        return self.not_future(self.cleaned_data.get("date"))

    def selected_value(self, name):
        if self.is_bound:
            return self.data.get(self.add_prefix(name))
        if self.initial:
            value = self.initial.get(name)
            if value:
                return value
        if self.instance and self.instance.pk:
            return getattr(self.instance, f"{name}_id", None)
        return None

    def set_lookup(self, name, include=None):
        field = self.fields[name]
        if include:
            field.widget.include = str(include)
        value = self.selected_value(name)
        if not value:
            return
        try:
            obj = field.queryset.filter(pk=value).first()
        except (ValidationError, ValueError):
            obj = None
        if obj:
            field.widget.selected_label = field.label_from_instance(obj)
            field.widget.selected_name = obj.full_name
            field.widget.selected_meta = obj.lookup_meta
            field.widget.selected_initials = obj.initials
            field.widget.include = str(obj.pk)


class BaptismForm(SacramentForm):
    KIND = "baptism"

    class Meta:
        model = Baptism
        fields = ["congregant", "date", "place", "minister", "father_name", "mother_name", "godparents", "register_no", "certificate_file", "notes"]
        widgets = {"date": DateInput(), "certificate_file": FileUploadInput()}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        people = congregant_qs(self.user, self.parish)
        pk = self.instance.congregant_id
        qs = people.filter(baptism__isnull=True) | people.filter(pk=pk) if pk else people.filter(baptism__isnull=True)
        self.fields["congregant"] = people_field("Person", qs.order_by("last_name", "first_name"), "unbaptised")
        self.set_lookup("congregant", include=pk)
        if pk:
            self.fields["congregant"].disabled = True

    def clean(self):
        data = super().clean()
        person, when = data.get("congregant"), data.get("date")
        if person and when and person.date_of_birth and when < person.date_of_birth:
            self.add_error("date", "The baptism cannot be before the date of birth.")
        return data


class ConfirmationForm(SacramentForm):
    KIND = "confirmation"

    class Meta:
        model = Confirmation
        fields = ["congregant", "date", "place", "minister", "confirmation_name", "sponsor", "register_no", "certificate_file", "notes"]
        widgets = {"date": DateInput(), "certificate_file": FileUploadInput()}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        people = congregant_qs(self.user, self.parish).filter(baptism__isnull=False)
        pk = self.instance.congregant_id
        qs = people.filter(confirmation__isnull=True) | people.filter(pk=pk) if pk else people.filter(confirmation__isnull=True)
        self.fields["congregant"] = people_field(
            "Person", qs.order_by("last_name", "first_name"), "confirmable",
            help_text="Linked to Congregants. Only baptised people who are not yet confirmed are listed.",
        )
        self.set_lookup("congregant", include=pk)
        if pk:
            self.fields["congregant"].disabled = True

    def clean(self):
        data = super().clean()
        person, when = data.get("congregant"), data.get("date")
        baptism = getattr(person, "baptism", None) if person else None
        if baptism and when and when < baptism.date:
            self.add_error("date", "Confirmation cannot be before baptism.")
        return data


class MarriageForm(SacramentForm):
    KIND = "marriage"

    class Meta:
        model = Marriage
        fields = ["groom", "groom_name", "bride", "bride_name", "date", "place", "minister", "witnesses", "register_no", "certificate_file", "notes"]
        widgets = {"date": DateInput(), "certificate_file": FileUploadInput()}
        labels = {"groom_name": "Groom (if not in the register)", "bride_name": "Bride (if not in the register)"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        people = congregant_qs(self.user, self.parish).order_by("last_name", "first_name")
        self.fields["groom"] = people_field("Groom", people.filter(gender__in=["M", ""]), "groom", help_text="Linked to Congregants, or type a name below.", required=False)
        self.fields["bride"] = people_field("Bride", people.filter(gender__in=["F", ""]), "bride", help_text="Linked to Congregants, or type a name below.", required=False)
        self.fields["groom"].empty_label = "Choose from the register"
        self.fields["bride"].empty_label = "Choose from the register"
        self.set_lookup("groom", include=self.instance.groom_id)
        self.set_lookup("bride", include=self.instance.bride_id)

    def clean(self):
        data = super().clean()
        for side in ("groom", "bride"):
            person = data.get(side)
            if person:
                data[f"{side}_name"] = person.full_name
            elif not (data.get(f"{side}_name") or "").strip():
                self.add_error(f"{side}_name", f"Choose the {side} from the register or type their name.")
        if data.get("groom") and data.get("groom") == data.get("bride"):
            self.add_error("bride", "The bride and groom cannot be the same person.")
        return data


class PersonSacramentForm(SacramentForm):
    SCOPE = "baptised"
    HELP = "Only baptised people are listed."

    def eligible(self, people):
        return people.filter(baptism__isnull=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        people = congregant_qs(self.user, self.parish)
        pk = self.instance.congregant_id
        qs = people.filter(pk=pk) if pk else self.eligible(people)
        self.fields["congregant"] = people_field("Person", qs.order_by("last_name", "first_name"), self.SCOPE, help_text=self.HELP)
        self.set_lookup("congregant", include=pk)
        if pk:
            self.fields["congregant"].disabled = True

    def clean(self):
        data = super().clean()
        person, when = data.get("congregant"), data.get("date")
        baptism = getattr(person, "baptism", None) if person else None
        if baptism and when and when < baptism.date:
            self.add_error("date", "This cannot be before the baptism.")
        return data


class FirstCommunionForm(PersonSacramentForm):
    KIND = "communion"
    SCOPE = "communicable"
    HELP = "Only baptised people without a first communion record are listed."

    class Meta:
        model = FirstCommunion
        fields = ["congregant", "date", "place", "minister", "register_no", "certificate_file", "notes"]
        widgets = {"date": DateInput(), "certificate_file": FileUploadInput()}

    def eligible(self, people):
        return people.filter(baptism__isnull=False, first_communion__isnull=True)


class OrdinationForm(PersonSacramentForm):
    KIND = "ordination"

    class Meta:
        model = Ordination
        fields = ["congregant", "order", "date", "place", "minister", "register_no", "certificate_file", "notes"]
        widgets = {"date": DateInput(), "certificate_file": FileUploadInput()}
