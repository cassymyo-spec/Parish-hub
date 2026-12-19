from django import forms
from django.utils import timezone
from accounts.forms import StyledMixin
from core.crud import ScopedForm, DateInput
from people.models import Congregant
from .models import Guild, GuildMembership

class GuildForm(ScopedForm):
    class Meta:
        model = Guild
        fields = ["name", "age_group", "patron", "leader", "meeting_day", "description", "is_active"]
        widgets = {"description": forms.Textarea(attrs={"rows": 3})}

    def clean_name(self):
        name = self.cleaned_data["name"].strip()
        if Guild.objects.filter(parish=self.parish, name__iexact=name).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("A guild with this name already exists in this parish.")
        return name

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
