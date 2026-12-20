from django import forms
from .models import FinanceAccount, FinanceCategory, FinanceTransaction


class FinanceTransactionForm(forms.ModelForm):
    class Meta:
        model = FinanceTransaction
        fields = ["kind", "date", "account", "category", "reference", "description", "amount", "payer_payee", "notes", "status"]
        labels = {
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
            "date": forms.DateInput(attrs={"type": "date"}),
            "amount": forms.NumberInput(attrs={"min": "0.01", "step": "0.01", "inputmode": "decimal", "placeholder": "0.00"}),
            "reference": forms.TextInput(attrs={"placeholder": "e.g. RCPT-001", "maxlength": "60"}),
            "description": forms.TextInput(attrs={"placeholder": "e.g. Sunday offerings"}),
            "payer_payee": forms.TextInput(attrs={"placeholder": "Name of payer or payee"}),
            "notes": forms.Textarea(attrs={"rows": 3, "placeholder": "Optional notes"}),
        }

    def __init__(self, *args, parish=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.parish = parish
        if parish:
            self.fields["account"].queryset = parish.finance_accounts.filter(is_active=True)
            self.fields["category"].queryset = parish.finance_categories.filter(is_active=True)
        self.fields["account"].empty_label = "Select an account"
        self.fields["category"].empty_label = "Select a category"
        if not self.is_bound and not self.instance.pk:
            self.fields["kind"].initial = "income"
            self.fields["status"].initial = "posted"
        self.fields["status"].choices = [("posted", "Posted"), ("draft", "Draft")]
        self.fields["reference"].required = False
        self.fields["payer_payee"].required = False
        self.fields["notes"].required = False

    def clean(self):
        data = super().clean()
        category = data.get("category")
        kind = data.get("kind")
        if category and kind and category.kind != kind:
            self.add_error("category", "Choose a category for the selected transaction type.")
        return data


class FinanceCategoryForm(forms.ModelForm):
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
