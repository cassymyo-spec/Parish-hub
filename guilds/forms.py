from django import forms
from django.utils import timezone
from accounts.forms import StyledMixin
from core.crud import ScopedForm, DateInput
from people.models import Congregant
from .models import Guild, GuildMembership

class GuildForm(ScopedForm):
    advisors = forms.ModelMultipleChoiceField(
        queryset=Congregant.objects.none(), required=False,
        widget=forms.SelectMultiple(attrs={"class": "input guild-advisors", "data-searchable": "true", "size": 1}),
        help_text="For youth guilds only. Select one or more congregants.",
    )

    class Meta:
        model = Guild
        fields = ["name", "age_group", "leader", "meeting_day", "advisors", "description", "is_active"]
        widgets = {"description": forms.Textarea(attrs={"rows": 2})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["advisors"].queryset = Congregant.objects.filter(parish=self.parish, status="active").order_by("first_name", "last_name")
        self.fields["advisors"].label = "Advisors"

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
        self.fields["congregant"].queryset = Congregant.objects.filter(parish=self.parish, status="active").exclude(pk__in=active_ids)

class TransferForm(ScopedForm):
    to_guild = forms.ModelChoiceField(queryset=Guild.objects.none(), label="Transfer to guild")
    transfer_date = forms.DateField(initial=timezone.localdate, widget=DateInput())
    notes = forms.CharField(required=False, widget=forms.TextInput(attrs={"placeholder": "Reason or transfer note"}))

    def __init__(self, *args, current_guild=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["to_guild"].queryset = Guild.objects.filter(parish=self.parish, is_active=True).exclude(pk=getattr(current_guild, "pk", None))
