from datetime import date
from decimal import Decimal
from django.core.exceptions import ValidationError
from django.test import TestCase
from core.models import Parish
from .models import FinanceAccount, FinanceCategory, FinanceTransaction


class FinanceLedgerTests(TestCase):
    def setUp(self):
        self.parish = Parish.objects.create(name="St Mary's")
        self.cash = FinanceAccount.objects.create(parish=self.parish, name="Main Cash", opening_balance=Decimal("100.00"), opening_date=date(2026, 1, 1))
        self.income = FinanceCategory.objects.create(parish=self.parish, name="Offerings", kind="income")
        self.expense = FinanceCategory.objects.create(parish=self.parish, name="Utilities", kind="expense")

    def entry(self, kind, category, amount, ref):
        return FinanceTransaction.objects.create(
            parish=self.parish, account=self.cash, category=category, kind=kind,
            date=date(2026, 1, 10), description=ref, amount=Decimal(amount), reference=ref,
        )

    def test_account_balance_uses_posted_receipts_and_payments(self):
        self.entry("income", self.income, "250.00", "R-1")
        self.entry("expense", self.expense, "75.00", "P-1")
        self.assertEqual(self.cash.balance_at(date(2026, 1, 31)), Decimal("275.00"))

    def test_drafts_and_voids_do_not_change_balance(self):
        item = self.entry("income", self.income, "50.00", "R-2")
        item.status = "draft"
        item.save()
        self.assertEqual(self.cash.balance_at(date(2026, 1, 31)), Decimal("100.00"))

    def test_category_kind_must_match_entry_kind(self):
        with self.assertRaises(ValidationError):
            FinanceTransaction.objects.create(
                parish=self.parish, account=self.cash, category=self.expense, kind="income",
                date=date(2026, 1, 10), description="Bad category", amount=Decimal("10.00"),
            )

    def test_opening_balance_not_available_before_opening_date(self):
        self.assertEqual(self.cash.balance_at(date(2025, 12, 31)), Decimal("0.00"))
