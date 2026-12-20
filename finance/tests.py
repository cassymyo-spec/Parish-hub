from datetime import date
from decimal import Decimal
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from accounts.models import Role, User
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


class FinanceViewTests(TestCase):
    def setUp(self):
        self.parish = Parish.objects.create(name="St Mary's")
        self.user = User.objects.create_user(
            "treasurer@example.org", "Strong-pass-123", first_name="Tari", last_name="Treasurer",
            parish=self.parish, role=Role.objects.get(name="Parish Admin"),
        )
        self.cash = FinanceAccount.objects.create(
            parish=self.parish, name="Main Cash", opening_balance=Decimal("100.00"), opening_date=date(2026, 1, 1),
        )
        self.income = FinanceCategory.objects.create(parish=self.parish, name="Offerings", kind="income")
        self.expense = FinanceCategory.objects.create(parish=self.parish, name="Utilities", kind="expense")
        self.client.force_login(self.user)

    def ajax_post(self, url, data):
        return self.client.post(url, data, HTTP_X_REQUESTED_WITH="XMLHttpRequest")

    def test_quick_category_create_defaults_to_active(self):
        response = self.ajax_post(
            reverse("finance:category_create"), {"kind": "expense", "name": "Repairs and maintenance"},
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        created = FinanceCategory.objects.get(pk=data["id"])
        self.assertTrue(created.is_active)
        self.assertEqual(created.parish, self.parish)
        self.assertEqual(data["label"], "Expense · Repairs and maintenance")

    def test_quick_category_duplicate_returns_readable_error(self):
        response = self.ajax_post(
            reverse("finance:category_create"), {"kind": "income", "name": "Offerings"},
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("already exists", response.json()["error"])
        self.assertEqual(FinanceCategory.objects.filter(parish=self.parish, kind="income", name="Offerings").count(), 1)

    def test_transaction_filters_modal_and_responsive_table_render(self):
        FinanceTransaction.objects.create(
            parish=self.parish, account=self.cash, category=self.expense, kind="expense",
            date=date(2026, 1, 10), description="Electricity bill", amount=Decimal("75.00"), reference="UTIL-1",
            created_by=self.user, updated_by=self.user,
        )
        response = self.client.get(reverse("finance:transactions"), {"start": "2026-01-01", "end": "2026-01-31"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'id="transaction-filter-modal"')
        self.assertContains(response, "fin-responsive-table")
        self.assertContains(response, "Electricity bill")

    def test_invalid_filter_ids_do_not_error(self):
        for name in ("transactions", "cashbook"):
            response = self.client.get(reverse(f"finance:{name}"), {"category": "not-a-uuid", "account": "also-bad"})
            self.assertEqual(response.status_code, 200)

    def test_accounts_page_shows_formatted_balance(self):
        FinanceTransaction.objects.create(
            parish=self.parish, account=self.cash, category=self.income, kind="income",
            date=date(2026, 1, 10), description="Sunday offering", amount=Decimal("1250.00"),
            created_by=self.user, updated_by=self.user,
        )
        response = self.client.get(reverse("finance:accounts"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Main Cash")
        self.assertContains(response, "$1,350.00")
    def test_add_category_modal_opens_and_preselects_kind(self):
        response = self.client.get(
            reverse("finance:category_create"), {"kind": "expense"}, HTTP_HX_REQUEST="true",
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'class="modal-backdrop"')
        self.assertContains(response, "Add category")
        self.assertContains(response, 'value="expense" selected')
        self.assertContains(response, "Save category")

    def test_add_category_modal_post_creates_and_redirects(self):
        response = self.client.post(
            reverse("finance:category_create"),
            {"kind": "expense", "name": "Repairs", "is_active": "on"},
            HTTP_HX_REQUEST="true",
        )
        self.assertEqual(response.status_code, 204)
        self.assertEqual(response.headers["HX-Redirect"], reverse("finance:categories"))
        self.assertTrue(
            FinanceCategory.objects.filter(parish=self.parish, name="Repairs", kind="expense", is_active=True).exists()
        )

    def test_add_category_modal_duplicate_stays_open_with_error(self):
        response = self.client.post(
            reverse("finance:category_create"),
            {"kind": "income", "name": "Offerings", "is_active": "on"},
            HTTP_HX_REQUEST="true",
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'class="modal-backdrop"')
        self.assertContains(response, "already exists")

    def test_add_account_modal_opens(self):
        response = self.client.get(reverse("finance:account_create"), HTTP_HX_REQUEST="true")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'class="modal-backdrop"')
        self.assertContains(response, "Add account")
        self.assertContains(response, "Save account")

    def test_add_account_modal_post_creates_and_redirects(self):
        response = self.client.post(
            reverse("finance:account_create"),
            {
                "name": "Parish Bank", "account_type": "bank", "opening_balance": "250.00",
                "opening_date": "2026-01-01", "is_active": "on",
            },
            HTTP_HX_REQUEST="true",
        )
        self.assertEqual(response.status_code, 204)
        self.assertEqual(response.headers["HX-Redirect"], reverse("finance:accounts"))
        account = FinanceAccount.objects.get(parish=self.parish, name="Parish Bank")
        self.assertEqual(account.opening_balance, Decimal("250.00"))
        self.assertTrue(account.is_active)

    def test_quick_account_create_defaults_to_active(self):
        response = self.ajax_post(
            reverse("finance:account_create"),
            {
                "name": "Youth Fund", "account_type": "cash", "opening_balance": "25.00",
                "opening_date": "2026-01-01",
            },
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        account = FinanceAccount.objects.get(pk=data["id"])
        self.assertTrue(account.is_active)
        self.assertEqual(data["label"], "Youth Fund")

    def test_quick_account_duplicate_returns_readable_error(self):
        response = self.ajax_post(
            reverse("finance:account_create"),
            {"name": "Main Cash", "account_type": "cash", "opening_balance": "0.00", "opening_date": "2026-01-01"},
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("already exists", response.json()["error"])

    def test_colored_income_expense_dots_are_not_rendered(self):
        categories = self.client.get(reverse("finance:categories"))
        self.assertEqual(categories.status_code, 200)
        self.assertNotContains(categories, "fin-category-dot")
        cashbook = self.client.get(reverse("finance:cashbook"))
        self.assertEqual(cashbook.status_code, 200)
        self.assertNotContains(cashbook, "fin-ledger-dot")
        dashboard = self.client.get(reverse("finance:dashboard"))
        self.assertEqual(dashboard.status_code, 200)
        self.assertNotContains(dashboard, "legend-income")
