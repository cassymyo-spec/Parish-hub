from datetime import date

from django.test import TestCase
from django.urls import reverse

from accounts.models import Role, User
from core.models import Parish
from finance.models import FinanceAccount, FinanceTransaction
from guilds.models import Guild


class DefaultRoleTests(TestCase):
    def setUp(self):
        self.parish = Parish.objects.create(name="P")
        self.admin = self.user("admin", "Parish Admin")

    def user(self, name, role):
        return User.objects.create_user(f"{name}@x.org", "Pass12345!x", parish=self.parish,
                                        role=Role.available(self.parish).get(name=role), first_name=name, last_name="T")

    def status(self, name, *args):
        return self.client.get(reverse(name, args=args)).status_code

    def test_what_each_role_opens(self):
        pages = ["people:congregant_list", "finance:dashboard", "governance:list", "communications:list",
                 "guilds:list", "accounts:user_list"]
        expected = {
            "Parish Treasurer": [200, 200, 200, 403, 403, 403],
            "Guild Treasurer": [200, 403, 200, 403, 403, 403],
            "Secretary": [200, 403, 403, 200, 200, 403],
            "Vice Secretary": [200, 403, 403, 200, 200, 403],
            "Chairman": [200, 200, 200, 200, 200, 200],
            "Committee Member": [200, 403, 200, 200, 200, 403],
        }
        for number, (role, codes) in enumerate(expected.items()):
            self.client.force_login(self.user(f"u{number}", role))
            self.assertEqual([self.status(p) for p in pages], codes, role)
        for role in ("Chairman", "Vice Chairman", "Committee Member"):
            codes = Role.objects.get(name=role, parish=None).codes
            self.assertTrue(all(code.endswith(".view") for code in codes), role)

    def test_guild_treasurer_only_handles_their_own_guild(self):
        treasurer = self.user("gt", "Guild Treasurer")
        mine = Guild.objects.create(parish=self.parish, name="Mine")
        other = Guild.objects.create(parish=self.parish, name="Other")
        mine.treasurers.add(treasurer)
        for guild in (mine, other):
            FinanceAccount.objects.create(parish=self.parish, guild=guild, name=guild.name, opening_date=date(2026, 1, 1))
        self.client.force_login(treasurer)
        self.assertRedirects(self.client.get(reverse("guilds:mine")), reverse("guilds:detail", args=[mine.pk]))
        data = {"kind": "income", "date": "2026-02-01", "amount": "5", "description": "Dues"}
        for guild in (mine, other):
            self.client.post(reverse("guilds:money_add", args=[guild.pk]), dict(data, account=guild.accounts.get().pk))
        self.assertEqual([t.account.guild for t in FinanceTransaction.objects.all()], [mine])
        self.assertEqual(self.status("guilds:detail", other.pk), 403)

    def test_admin_can_edit_a_default_role_for_their_parish_only(self):
        secretary = self.user("sec", "Secretary")
        shared = secretary.role
        self.client.force_login(self.admin)
        self.client.post(reverse("accounts:role_edit", args=[shared.pk]),
                         {"description": "d", "perm": ["meetings.view"]})
        secretary.refresh_from_db()
        self.assertEqual((secretary.role.parish, secretary.role.codes), (self.parish, {"meetings.view"}))
        self.assertEqual(secretary.memberships.get().role, secretary.role)
        shared.refresh_from_db()
        self.assertIn("guilds.create", shared.codes)
        self.assertEqual(Role.available(self.parish).filter(name="Secretary").count(), 1)
        self.assertIn(shared, Role.available(Parish.objects.create(name="Q")))
