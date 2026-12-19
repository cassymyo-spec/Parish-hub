from django import forms
from django.utils import timezone
from accounts.forms import StyledMixin
from core.crud import ScopedForm, DateInput
from people.models import Congregant
from .models import Guild, GuildMembership

class GuildForm(ScopedForm):
    advisors = forms.ModelMultipleChoiceField(
        queryset=Congregant.objects.none(), required=False,
        widget=forms.SelectMultiple(attrs={"class": "input guild-advisors", "data-searchable": "true", "size": 6, "aria-label": "Select youth guild advisors"}),
        help_text="For youth guilds only. Select one or more congregants.",
    )

    class Meta:
        model = Guild
        fields = ["name", "age_group", "leader", "meeting_day", "advisors", "description", "is_active"]
        widgets = {"description": forms.Textarea(attrs={"rows": 2})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        advisor_qs = Congregant.objects.none()
        if self.parish is not None:
            advisor_qs = Congregant.objects.filter(
                parish=self.parish,
                status=Congregant.STATUSES[0][0],
            ).order_by("last_name", "first_name")
        self.fields["advisors"].queryset = advisor_qs
        self.fields["advisors"].label = "Advisors"
        self.fields["advisors"].help_text = "Youth guilds only. Search and select one or more congregants."

    def clean_name(self):
        name = self.cleaned_data["name"].strip()
        if Guild.objects.filter(parish=self.parish, name__iexact=name).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("A guild with this name already exists in this parish.")
        return name

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("age_group") != "youth":
            cleaned["advisors"] = Congregant.objects.none()
        return cleaned

    def save(self, commit=True):
        obj = super().save(commit=commit)
        if commit:
            obj.advisors.set(self.cleaned_data.get("advisors", []))
        return obj

class AddMemberForm(ScopedForm):
    congregant = forms.ModelChoiceField(queryset=Congregant.objects.none(), label="Congregant")
    joined_on = forms.DateField(initial=timezone.localdate, widget=DateInput())
    notes = forms.CharField(required=False, widget=forms.TextInput(attrs={"placeholder": "Optional membership note"}))

    def __init__(self, *args, guild=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.guild = guild
        active_ids = GuildMembership.objects.filter(parish=self.parish, status="active").values_list("congregant_id", flat=True)
        congregants = Congregant.objects.none()
        if self.parish is not None:
            congregants = Congregant.objects.filter(
                parish=self.parish, status=Congregant.STATUSES[0][0]
            ).exclude(pk__in=active_ids).order_by("last_name", "first_name")
        self.fields["congregant"].queryset = congregants
        self.fields["congregant"].widget.attrs.update({"class": "input guild-congregant-select"})

class TransferForm(ScopedForm):
    to_guild = forms.ModelChoiceField(queryset=Guild.objects.none(), label="Transfer to guild")
    transfer_date = forms.DateField(initial=timezone.localdate, widget=DateInput())
    notes = forms.CharField(required=False, widget=forms.TextInput(attrs={"placeholder": "Reason or transfer note"}))

    def __init__(self, *args, current_guild=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["to_guild"].queryset = Guild.objects.filter(parish=self.parish, is_active=True).exclude(pk=getattr(current_guild, "pk", None))
