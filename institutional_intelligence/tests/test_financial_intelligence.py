from datetime import date
from decimal import Decimal

from django.test import TestCase

from core.models import Parish
from finance.models import FinanceAccount, FinanceCategory, FinanceTransaction
from institutional_intelligence.services.financial_intelligence import build_financial_intelligence
from people.models import Congregant


class FinancialIntelligenceTests(TestCase):
    def setUp(self):
        self.parish = Parish.objects.create(name="Financial Parish")
        self.other_parish = Parish.objects.create(name="Outside Financial Parish")
        self.account = FinanceAccount.objects.create(
            parish=self.parish, name="Main Cash", opening_balance=Decimal("100.00"),
            opening_date=date(2026, 1, 1),
        )
        self.income = FinanceCategory.objects.create(
            parish=self.parish, name="Offerings", kind="income",
        )
        self.expense = FinanceCategory.objects.create(
            parish=self.parish, name="Utilities", kind="expense",
        )
        self.member = Congregant.objects.create(
            parish=self.parish, first_name="Tariro", last_name="Moyo", status="active",
        )

    def transaction(self, *, kind, category, amount, status="posted", congregant=None, parish=None):
        parish = parish or self.parish
        account = self.account if parish == self.parish else FinanceAccount.objects.create(
            parish=parish, name="Other Cash", opening_date=date(2026, 1, 1),
        )
        if category.parish_id != parish.pk:
            category = FinanceCategory.objects.create(parish=parish, name="Other", kind=kind)
        return FinanceTransaction.objects.create(
            parish=parish, account=account, category=category, kind=kind,
            date=date(2026, 1, 10), description="Test entry", amount=Decimal(amount),
            status=status, congregant=congregant,
        )

    def test_totals_use_only_posted_transactions_and_are_parish_scoped(self):
        self.transaction(kind="income", category=self.income, amount="250.00")
        self.transaction(kind="expense", category=self.expense, amount="75.00")
        self.transaction(kind="income", category=self.income, amount="900.00", status="draft")
        self.transaction(kind="income", category=self.income, amount="500.00", status="void")
        self.transaction(kind="income", category=self.income, amount="1000.00", parish=self.other_parish)

        report = build_financial_intelligence(
            Parish.objects.filter(pk=self.parish.pk), date(2026, 1, 1), date(2026, 1, 31),
        )
        self.assertEqual(report["income"], Decimal("250.00"))
        self.assertEqual(report["expenditure"], Decimal("75.00"))
        self.assertEqual(report["net"], Decimal("175.00"))
        self.assertEqual(report["opening_balance"], Decimal("100.00"))
        self.assertEqual(report["closing_balance"], Decimal("275.00"))
        self.assertEqual([row["name"] for row in report["parish_comparisons"]], ["Financial Parish"])

    def test_mugove_and_chegumi_are_reported_as_giving_not_debt(self):
        mugove = FinanceCategory.objects.get(parish=self.parish, system_key="mugove")
        chegumi = FinanceCategory.objects.get(parish=self.parish, system_key="chegumi")
        self.transaction(kind="income", category=mugove, amount="20.00", congregant=self.member)
        self.transaction(kind="income", category=chegumi, amount="30.00", congregant=self.member)
        report = build_financial_intelligence(
            Parish.objects.filter(pk=self.parish.pk), date(2026, 1, 1), date(2026, 1, 31),
        )
        self.assertEqual(report["giving"]["mugove"], Decimal("20.00"))
        self.assertEqual(report["giving"]["chegumi"], Decimal("30.00"))
        self.assertEqual(report["giving"]["total"], Decimal("50.00"))
        self.assertEqual(report["giving"]["contributors"], 1)
        self.assertFalse(report["outstanding_contributions_available"])

    def test_financial_service_returns_zero_totals_for_empty_period(self):
        report = build_financial_intelligence(
            Parish.objects.filter(pk=self.parish.pk), date(2026, 2, 1), date(2026, 2, 28),
        )
        self.assertEqual(report["income"], Decimal("0.00"))
        self.assertEqual(report["expenditure"], Decimal("0.00"))
        self.assertEqual(report["closing_balance"], Decimal("100.00"))
