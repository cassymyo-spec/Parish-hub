from datetime import date

from django import forms

from core.crud import DateInput, ScopedForm
from people.models import Congregant
from people.views import congregant_qs

from .models import Baptism, Confirmation, Marriage


class PersonChoice(forms.ModelChoiceField):
    def label_from_instance(self, c):
        extra = f" (b. {c.date_of_birth.year})" if c.date_of_birth else ""
        where = f", {c.outstation.name}" if c.outstation_id else ""
        return f"{c.full_name}{extra}{where}"


def people_field(label, queryset, help_text="Not listed? Add the person under Congregants first.", required=True):
    return PersonChoice(
        queryset=queryset, label=label, required=required, empty_label="Choose a person", help_text=help_text,
        widget=forms.Select(attrs={"class": "select"}),
    )


class SacramentForm(ScopedForm):
    def not_future(self, value):
        if value and value > date.today():
            raise forms.ValidationError("The date cannot be in the future.")
        return value

    def clean_date(self):
        return self.not_future(self.cleaned_data.get("date"))


class BaptismForm(SacramentForm):
    class Meta:
        model = Baptism
        fields = ["congregant", "date", "place", "minister", "father_name", "mother_name", "godparents", "register_no", "notes"]
        widgets = {"date": DateInput()}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        people = congregant_qs(self.user, self.parish)
        pk = self.instance.congregant_id
        qs = people.filter(baptism__isnull=True) | people.filter(pk=pk) if pk else people.filter(baptism__isnull=True)
        self.fields["congregant"] = people_field("Person", qs.order_by("last_name", "first_name"))
        if pk:
            self.fields["congregant"].disabled = True

    def clean(self):
        data = super().clean()
        person, when = data.get("congregant"), data.get("date")
        if person and when and person.date_of_birth and when < person.date_of_birth:
            self.add_error("date", "The baptism cannot be before the date of birth.")
        return data


class ConfirmationForm(SacramentForm):
    class Meta:
        model = Confirmation
        fields = ["congregant", "date", "place", "minister", "confirmation_name", "sponsor", "register_no", "notes"]
        widgets = {"date": DateInput()}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        people = congregant_qs(self.user, self.parish).filter(baptism__isnull=False)
        pk = self.instance.congregant_id
        qs = people.filter(confirmation__isnull=True) | people.filter(pk=pk) if pk else people.filter(confirmation__isnull=True)
        self.fields["congregant"] = people_field(
            "Person", qs.order_by("last_name", "first_name"),
            help_text="Only baptised people who are not yet confirmed are listed.",
        )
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
    class Meta:
        model = Marriage
        fields = ["groom", "groom_name", "bride", "bride_name", "date", "place", "minister", "witnesses", "register_no", "notes"]
        widgets = {"date": DateInput()}
        labels = {"groom_name": "Groom (if not in the register)", "bride_name": "Bride (if not in the register)"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        people = congregant_qs(self.user, self.parish).order_by("last_name", "first_name")
        self.fields["groom"] = people_field("Groom", people.filter(gender__in=["M", ""]), help_text="", required=False)
        self.fields["bride"] = people_field("Bride", people.filter(gender__in=["F", ""]), help_text="", required=False)
        self.fields["groom"].empty_label = "Choose from the register"
        self.fields["bride"].empty_label = "Choose from the register"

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
