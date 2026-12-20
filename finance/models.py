import uuid
from decimal import Decimal
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Sum
from django.utils import timezone
from core.models import Parish, SyncModel


class FinanceCategory(SyncModel):
    KIND_CHOICES = [("income", "Income"), ("expense", "Expense")]
    parish = models.ForeignKey(Parish, on_delete=models.CASCADE, related_name="finance_categories")
    name = models.CharField(max_length=100)
    kind = models.CharField(max_length=10, choices=KIND_CHOICES)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["kind", "name"]
        constraints = [models.UniqueConstraint(fields=["parish", "name", "kind"], name="uniq_finance_category_kind")]

    def __str__(self):
        return f"{self.get_kind_display()} · {self.name}"


class FinanceAccount(SyncModel):
    ACCOUNT_TYPES = [("cash", "Cash"), ("bank", "Bank")]
    parish = models.ForeignKey(Parish, on_delete=models.CASCADE, related_name="finance_accounts")
    name = models.CharField(max_length=100)
    account_type = models.CharField(max_length=8, choices=ACCOUNT_TYPES, default="cash")
    opening_balance = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    opening_date = models.DateField(default=timezone.localdate)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["account_type", "name"]
        constraints = [models.UniqueConstraint(fields=["parish", "name"], name="uniq_finance_account_name")]

    def __str__(self):
        return self.name

    def balance_at(self, end_date=None):
        end_date = end_date or timezone.localdate()
        if end_date < self.opening_date:
            return Decimal("0.00")
        totals = self.transactions.filter(status="posted", date__gte=self.opening_date, date__lte=end_date).aggregate(
            income=Sum("amount", filter=models.Q(kind="income")),
            expense=Sum("amount", filter=models.Q(kind="expense")),
        )
        return self.opening_balance + (totals["income"] or Decimal("0")) - (totals["expense"] or Decimal("0"))


class FinanceTransaction(SyncModel):
    KINDS = [("income", "Income / Receipt"), ("expense", "Expense / Payment")]
    STATUS = [("draft", "Draft"), ("posted", "Posted"), ("void", "Voided")]
    parish = models.ForeignKey(Parish, on_delete=models.CASCADE, related_name="finance_transactions")
    account = models.ForeignKey(FinanceAccount, on_delete=models.PROTECT, related_name="transactions")
    category = models.ForeignKey(FinanceCategory, on_delete=models.PROTECT, related_name="transactions")
    kind = models.CharField(max_length=10, choices=KINDS)
    date = models.DateField(default=timezone.localdate, db_index=True)
    reference = models.CharField(max_length=60, blank=True)
    description = models.CharField(max_length=255)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    payer_payee = models.CharField(max_length=160, blank=True)
    notes = models.TextField(blank=True)
    status = models.CharField(max_length=8, choices=STATUS, default="posted", db_index=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="finance_entries")
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="finance_updates")

    class Meta:
        ordering = ["-date", "-created_at"]
        indexes = [models.Index(fields=["parish", "date", "kind"]), models.Index(fields=["parish", "status", "date"])]

    def clean(self):
        errors = {}
        if self.amount is None or self.amount <= 0:
            errors["amount"] = "Amount must be greater than zero."
        if self.account_id and self.parish_id and self.account.parish_id != self.parish_id:
            errors["account"] = "Select an account belonging to this parish."
        if self.category_id and self.parish_id and self.category.parish_id != self.parish_id:
            errors["category"] = "Select a category belonging to this parish."
        if self.category_id and self.kind and self.category.kind != self.kind:
            errors["category"] = "Category type must match the transaction type."
        if self.account_id and self.date and self.date < self.account.opening_date:
            errors["date"] = "Transaction date cannot be earlier than this account's opening date."
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)
