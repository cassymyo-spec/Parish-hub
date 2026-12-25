from decimal import Decimal
from django import forms
from django.utils import timezone
from accounts.forms import StyledMixin
from accounts.models import ParishMembership, User
from core.crud import ScopedForm, DateInput
from people.models import Congregant
from finance.models import FinanceAccount, FinanceTransaction
from governance.models import LeadershipAppointment
from .models import Guild, GuildMembership

class GuildForm(ScopedForm):
    advisors = forms.ModelMultipleChoiceField(
        queryset=Congregant.objects.none(), required=False,
        widget=forms.SelectMultiple(attrs={"class": "input guild-advisors", "data-searchable": "true", "size": 6, "aria-label": "Select youth guild advisors"}),
        help_text="For youth guilds only. Select one or more congregants.",
    )

    class Meta:
        model = Guild
        fields = ["name", "age_group", "leader", "meeting_day", "treasurers", "advisors", "description", "is_active"]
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
        treasurers = User.objects.none()
        if self.parish is not None:
            members = ParishMembership.objects.filter(parish=self.parish, is_active=True).select_related("role")
            ids = [m.user_id for m in members if m.role and "guild_finance.view" in m.role.codes and not m.role.grants_all]
            treasurers = User.objects.filter(pk__in=ids, is_active=True)
        self.fields["treasurers"].queryset = treasurers
        self.fields["treasurers"].required = False
        self.fields["treasurers"].help_text = "Users with a guild treasurer role. They can manage this guild's money."
        if not self.instance._state.adding:
            self.initial["treasurers"] = list(self.instance.treasurers.all())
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
            obj.treasurers.set(self.cleaned_data.get("treasurers", []))
        return obj

class MembershipForm(StyledMixin, forms.Form):
    """Plain form: these screens do not edit a single model."""

    def __init__(self, *args, parish=None, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.parish, self.user = parish, user


class AddMemberForm(MembershipForm):
    congregant = forms.ModelChoiceField(queryset=Congregant.objects.none(), label="Congregant", widget=forms.RadioSelect, empty_label=None)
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

class TransferForm(MembershipForm):
    to_guild = forms.ModelChoiceField(queryset=Guild.objects.none(), label="Transfer to guild")
    transfer_date = forms.DateField(initial=timezone.localdate, widget=DateInput())
    notes = forms.CharField(required=False, widget=forms.TextInput(attrs={"placeholder": "Reason or transfer note"}))

    def __init__(self, *args, current_guild=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["to_guild"].queryset = Guild.objects.filter(parish=self.parish, is_active=True).exclude(pk=getattr(current_guild, "pk", None))


class TermForm(MembershipForm):
    term_start = forms.DateField(label="Term starts", initial=timezone.localdate, widget=DateInput())


class OfficerForm(MembershipForm):
    position = forms.ChoiceField(choices=LeadershipAppointment.POSITION_CHOICES)
    congregant = forms.ModelChoiceField(queryset=Congregant.objects.none(), label="Member", widget=forms.RadioSelect, empty_label=None)

    def __init__(self, *args, term, **kwargs):
        super().__init__(*args, **kwargs)
        self.term = term
        members = term.guild.memberships.filter(status="active").values("congregant_id")
        self.fields["congregant"].queryset = Congregant.objects.filter(pk__in=members).exclude(guild_offices__term=term)

    def clean_position(self):
        position = self.cleaned_data["position"]
        if position != "committee_member" and self.term.officers.filter(position=position).exists():
            raise forms.ValidationError("This position is already filled for this term.")
        return position


class GuildAccountForm(MembershipForm):
    name = forms.CharField(label="Account name", max_length=100)
    account_type = forms.ChoiceField(label="Type", choices=FinanceAccount.ACCOUNT_TYPES)
    opening_balance = forms.DecimalField(max_digits=14, decimal_places=2, initial=0)
    opening_date = forms.DateField(initial=timezone.localdate, widget=DateInput())

    def clean_name(self):
        name = self.cleaned_data["name"].strip()
        if FinanceAccount.objects.filter(parish=self.parish, name__iexact=name).exists():
            raise forms.ValidationError("An account with this name already exists.")
        return name


class GuildMoneyForm(MembershipForm):
    kind = forms.ChoiceField(label="Type", choices=FinanceTransaction.KINDS)
    account = forms.ModelChoiceField(queryset=FinanceAccount.objects.none())
    date = forms.DateField(initial=timezone.localdate, widget=DateInput())
    amount = forms.DecimalField(max_digits=14, decimal_places=2, min_value=Decimal("0.01"))
    description = forms.CharField(max_length=255)
    payer_payee = forms.CharField(label="Received from / paid to", max_length=160, required=False)

    def __init__(self, *args, guild, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["account"].queryset = guild.accounts.filter(is_active=True)

    def clean(self):
        data = super().clean()
        account, when = data.get("account"), data.get("date")
        if account and when and when < account.opening_date:
            self.add_error("date", "This is before the account's opening date.")
        return data


class GuildTransferForm(MembershipForm):
    from_account = forms.ModelChoiceField(label="From guild account", queryset=FinanceAccount.objects.none())
    to_account = forms.ModelChoiceField(label="To parish account", queryset=FinanceAccount.objects.none())
    date = forms.DateField(initial=timezone.localdate, widget=DateInput())
    amount = forms.DecimalField(max_digits=14, decimal_places=2, min_value=Decimal("0.01"))
    note = forms.CharField(max_length=120, required=False)

    def __init__(self, *args, guild, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["from_account"].queryset = guild.accounts.filter(is_active=True)
        self.fields["to_account"].queryset = FinanceAccount.objects.filter(parish=self.parish, guild__isnull=True, is_active=True)

    def clean_date(self):
        when = self.cleaned_data["date"]
        if when > timezone.localdate():
            raise forms.ValidationError("The date cannot be in the future.")
        return when

    def clean(self):
        data = super().clean()
        source, target, when, amount = (data.get(k) for k in ("from_account", "to_account", "date", "amount"))
        if when and any(a and when < a.opening_date for a in (source, target)):
            self.add_error("date", "This is before an account's opening date.")
        elif source and when and amount:
            available = min(source.balance_at(when), source.balance_at())
            if amount > available:
                self.add_error("amount", f"Only {available:.2f} is available in this account.")
        return data
