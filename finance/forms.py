from django import forms
from .models import FinanceCategory, FinanceTransaction

class FinanceTransactionForm(forms.ModelForm):
    class Meta:
        model = FinanceTransaction
        fields = ["kind", "date", "account", "category", "reference", "description", "amount", "payer_payee", "notes", "status"]
        widgets = {
            "date": forms.DateInput(attrs={"type": "date"}),
            "notes": forms.Textarea(attrs={"rows": 3}),
        }

    def __init__(self, *args, parish=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.parish = parish
        if parish:
            self.fields["account"].queryset = parish.finance_accounts.filter(is_active=True)
            kind = self.data.get("kind") or getattr(self.instance, "kind", "income")
            self.fields["category"].queryset = parish.finance_categories.filter(is_active=True)
        self.fields["kind"].initial = "income"
        self.fields["status"].choices = [("posted", "Posted"), ("draft", "Draft")]
        self.fields["status"].initial = "posted"
        self.fields["amount"].widget.attrs.update({"min": "0.01", "step": "0.01"})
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

from .models import FinanceAccount

class FinanceAccountForm(forms.ModelForm):
    class Meta:
        model = FinanceAccount
        fields = ["name", "account_type", "opening_balance", "opening_date", "is_active"]
        widgets = {"opening_date": forms.DateInput(attrs={"type": "date"})}
