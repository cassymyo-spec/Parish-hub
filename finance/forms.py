from django import forms
from django.core.exceptions import ValidationError
from django.db.models import Q
from django.urls import reverse
from core.widgets import LookupSelect
from .models import FinanceAccount, FinanceCategory, FinanceTransaction


class CategorySelect(forms.Select):
    """Marks the default categories that need a congregant so the form can reveal that field."""

    congregant_ids = frozenset()

    def create_option(self, name, value, label, selected, index, subindex=None, attrs=None):
        option = super().create_option(name, value, label, selected, index, subindex=subindex, attrs=attrs)
        if str(value) in self.congregant_ids:
            option["attrs"]["data-congregant"] = "1"
        return option


class CongregantChoice(forms.ModelChoiceField):
    def label_from_instance(self, c):
        return c.choice_label


class FinanceTransactionForm(forms.ModelForm):
    @property
    def editing(self):
        return not self.instance._state.adding

    class Meta:
        model = FinanceTransaction
        fields = ["kind", "date", "account", "category", "congregant", "reference", "description", "amount", "payer_payee", "notes", "status"]
        labels = {
            "congregant": "Congregant",
            "date": "Transaction date",
            "account": "Account",
            "category": "Category",
            "description": "Description",
            "amount": "Amount",
            "payer_payee": "Received from / paid to",
            "notes": "Notes",
            "status": "Save as",
        }
        help_texts = {
            "reference": "Optional receipt or voucher number.",
            "payer_payee": "Name of the person or organisation.",
            "notes": "Optional supporting detail.",
        }
        widgets = {
            "category": CategorySelect(),
            "date": forms.DateInput(attrs={"type": "date"}),
            "amount": forms.NumberInput(attrs={"min": "0.01", "step": "0.01", "inputmode": "decimal", "placeholder": "0.00"}),
            "reference": forms.TextInput(attrs={"placeholder": "e.g. RCPT-001", "maxlength": "60"}),
            "description": forms.TextInput(attrs={"placeholder": "e.g. Sunday offerings"}),
            "payer_payee": forms.TextInput(attrs={"placeholder": "Name of payer or payee"}),
            "notes": forms.Textarea(attrs={"rows": 3, "placeholder": "Optional notes"}),
        }

    def __init__(self, *args, parish=None, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.parish = parish
        if parish:
            self.fields["account"].queryset = parish.finance_accounts.filter(is_active=True, guild__isnull=True)
            categories = parish.finance_categories.filter(is_active=True)
            self.fields["category"].queryset = categories
            self.fields["category"].widget.congregant_ids = frozenset(
                str(pk) for pk in categories.exclude(system_key="").values_list("pk", flat=True)
            )
        self.setup_congregant(parish, user)
        self.fields["description"].required = False
        self.fields["account"].empty_label = "Select an account"
        self.fields["category"].empty_label = "Select a category"
        if not self.is_bound and self.instance._state.adding:
            self.fields["kind"].initial = "income"
            self.fields["status"].initial = "posted"
        self.fields["status"].choices = [("posted", "Posted"), ("draft", "Draft")]
        self.fields["reference"].required = False
        self.fields["payer_payee"].required = False
        self.fields["notes"].required = False

    def setup_congregant(self, parish, user):
        from people.models import Congregant
        from people.views import congregant_qs

        people = Congregant.objects.none()
        if parish:
            people = Congregant.objects.filter(parish=parish)
            if user is not None:
                keep = Q(pk__in=congregant_qs(user, parish).values("pk"))
                if self.instance.congregant_id:
                    keep |= Q(pk=self.instance.congregant_id)
                people = people.filter(keep)
        widget = LookupSelect(
            attrs={"class": "input"},
            lookup_url=reverse("people:congregant_lookup"),
            placeholder="Search congregants…",
        )
        field = CongregantChoice(
            queryset=people, label="Congregant", required=False, empty_label="Choose a person", widget=widget,
            help_text="Linked to Congregants. Not listed? Add the person under Congregants first.",
        )
        self.fields["congregant"] = field
        if self.is_bound:
            value = self.data.get(self.add_prefix("congregant"))
        else:
            value = self.initial.get("congregant") or self.instance.congregant_id
        if not value:
            return
        try:
            person = people.filter(pk=value).select_related("outstation").first()
        except (ValidationError, ValueError):
            person = None
        if person:
            bound = field.widget
            bound.selected_label = person.choice_label
            bound.selected_name = person.full_name
            bound.selected_meta = person.lookup_meta
            bound.selected_initials = person.initials
            bound.include = str(person.pk)

    def clean(self):
        data = super().clean()
        category = data.get("category")
        kind = data.get("kind")
        if category and kind and category.kind != kind:
            self.add_error("category", "Choose a category for the selected transaction type.")
        person = data.get("congregant")
        if category and category.system_key and person:
            if not (data.get("payer_payee") or "").strip():
                data["payer_payee"] = person.full_name
            if not (data.get("description") or "").strip():
                data["description"] = f"{category.short_name} from {person.full_name}"
        if not (data.get("description") or "").strip() and "description" not in self.errors:
            self.add_error("description", "This field is required.")
        return data


class FinanceCategoryForm(forms.ModelForm):
    @property
    def editing(self):
        return not self.instance._state.adding

    class Meta:
        model = FinanceCategory
        fields = ["kind", "name", "is_active"]
        labels = {
            "kind": "Category type",
            "name": "Category name",
            "is_active": "Active for new transactions",
        }
        help_texts = {
            "name": "Use a clear name that will be easy to find later.",
            "is_active": "Inactive categories stay in history but cannot be selected for new transactions.",
        }
        widgets = {
            "name": forms.TextInput(attrs={"placeholder": "e.g. Tithes and offerings", "maxlength": "100"}),
        }

    def __init__(self, *args, parish=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.parish = parish or getattr(self.instance, "parish", None)
        if self.instance.pk and self.instance.system_key:
            for name in ("kind", "name", "is_active"):
                self.fields[name].disabled = True

    def clean(self):
        data = super().clean()
        name = data.get("name")
        kind = data.get("kind")
        if name and kind and self.parish:
            duplicates = FinanceCategory.objects.filter(parish=self.parish, name=name, kind=kind)
            if self.instance.pk:
                duplicates = duplicates.exclude(pk=self.instance.pk)
            if duplicates.exists():
                self.add_error("name", "A category with this name already exists for this type.")
        return data


class FinanceAccountForm(forms.ModelForm):
    @property
    def editing(self):
        return not self.instance._state.adding

    class Meta:
        model = FinanceAccount
        fields = ["name", "account_type", "opening_balance", "opening_date", "is_active"]
        labels = {
            "name": "Account name",
            "account_type": "Account type",
            "opening_balance": "Opening balance",
            "opening_date": "Opening date",
            "is_active": "Active account",
        }
        help_texts = {
            "name": "For example, Main Cash or Parish Bank Account.",
            "opening_balance": "Balance available on the opening date.",
            "opening_date": "Transactions cannot be dated before this.",
            "is_active": "Inactive accounts stay in history but are hidden from new transactions.",
        }
        widgets = {
            "opening_date": forms.DateInput(attrs={"type": "date"}),
            "opening_balance": forms.NumberInput(attrs={"step": "0.01", "inputmode": "decimal", "placeholder": "0.00"}),
            "name": forms.TextInput(attrs={"placeholder": "e.g. Main Cash"}),
        }

    def __init__(self, *args, parish=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.parish = parish or getattr(self.instance, "parish", None)

    def clean(self):
        data = super().clean()
        name = data.get("name")
        if name and self.parish:
            duplicates = FinanceAccount.objects.filter(parish=self.parish, name=name)
            if self.instance.pk:
                duplicates = duplicates.exclude(pk=self.instance.pk)
            if duplicates.exists():
                self.add_error("name", "An account with this name already exists.")
        return data
