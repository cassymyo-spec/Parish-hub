import uuid
from decimal import Decimal
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.db.models import Q, Sum
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.utils import timezone
from core.models import Parish, SyncModel

MUGOVE, CHEGUMI = "mugove", "chegumi"
SYSTEM_CATEGORIES = [
    (MUGOVE, "Mugove (monthly subs)", "Mugove"),
    (CHEGUMI, "Chegumi (tithe)", "Chegumi"),
]
SYSTEM_CATEGORY_SHORT = {key: short for key, _name, short in SYSTEM_CATEGORIES}


class FinanceCategory(SyncModel):
    KIND_CHOICES = [("income", "Income"), ("expense", "Expense")]
    parish = models.ForeignKey(Parish, on_delete=models.CASCADE, related_name="finance_categories")
    name = models.CharField(max_length=100)
    kind = models.CharField(max_length=10, choices=KIND_CHOICES)
    is_active = models.BooleanField(default=True)
    system_key = models.CharField(max_length=20, blank=True, default="", editable=False)

    class Meta:
        ordering = ["kind", "name"]
        constraints = [
            models.UniqueConstraint(fields=["parish", "name", "kind"], name="uniq_finance_category_kind"),
            models.UniqueConstraint(
                fields=["parish", "system_key"], condition=~Q(system_key=""), name="uniq_finance_category_system_key",
            ),
        ]

    def __str__(self):
        return f"{self.get_kind_display()} · {self.name}"

    @property
    def is_system(self):
        return bool(self.system_key)

    @property
    def short_name(self):
        return SYSTEM_CATEGORY_SHORT.get(self.system_key, self.name)


def ensure_default_categories(parish):
    """Mugove and Chegumi exist for every parish and always ask for a congregant."""
    for key, name, _short in SYSTEM_CATEGORIES:
        if FinanceCategory.objects.filter(parish=parish, system_key=key).exists():
            continue
        existing = FinanceCategory.objects.filter(parish=parish, kind="income", name=name).first()
        if existing:
            existing.system_key, existing.is_active = key, True
            existing.save(update_fields=["system_key", "is_active", "updated_at"])
        else:
            FinanceCategory.objects.create(parish=parish, kind="income", name=name, system_key=key)


@receiver(post_save, sender=Parish)
def create_default_categories(sender, instance, created, raw=False, **kwargs):
    if created and not raw:
        ensure_default_categories(instance)


class FinanceAccount(SyncModel):
    ACCOUNT_TYPES = [("cash", "Cash"), ("bank", "Bank")]
    parish = models.ForeignKey(Parish, on_delete=models.CASCADE, related_name="finance_accounts")
    name = models.CharField(max_length=100)
    guild = models.ForeignKey("guilds.Guild", null=True, blank=True, on_delete=models.PROTECT, related_name="accounts")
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
    congregant = models.ForeignKey("people.Congregant", null=True, blank=True, on_delete=models.PROTECT, related_name="finance_transactions")
    notes = models.TextField(blank=True)
    status = models.CharField(max_length=8, choices=STATUS, default="posted", db_index=True)
    transfer_ref = models.UUIDField(null=True, blank=True, editable=False, db_index=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="finance_entries")
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="finance_updates")

    class Meta:
        ordering = ["-date", "-created_at"]
        indexes = [models.Index(fields=["parish", "date", "kind"]), models.Index(fields=["parish", "status", "date"])]

    def void(self, user):
        """Voiding one side of a transfer voids both, so money is never lost or doubled."""
        legs = [self]
        if self.transfer_ref:
            legs = list(FinanceTransaction.objects.filter(parish_id=self.parish_id, transfer_ref=self.transfer_ref))
        with transaction.atomic():
            for leg in legs:
                leg.status, leg.updated_by = "void", user
                leg.save()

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
        if self.congregant_id and self.parish_id and self.congregant.parish_id != self.parish_id:
            errors["congregant"] = "Select a congregant belonging to this parish."
        if self.category_id and not self.category.system_key:
            self.congregant = None
        elif self.category_id and not self.congregant_id:
            errors["congregant"] = f"Select the congregant this {self.category.short_name} payment is from."
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)
