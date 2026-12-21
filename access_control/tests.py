from django.test import TestCase
from django.urls import reverse

from accounts.models import OrganizationMembership, Role, User
from core.models import Deanery, Diocese, Parish
from access_control.policies import accessible_parishes, can_access_parish


class HierarchicalAccessTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.diocese_a = Diocese.objects.create(name="Diocese A")
        cls.diocese_b = Diocese.objects.create(name="Diocese B")
        cls.deanery_a1 = Deanery.objects.create(diocese=cls.diocese_a, name="Deanery A1")
        cls.deanery_a2 = Deanery.objects.create(diocese=cls.diocese_a, name="Deanery A2")
        cls.deanery_b1 = Deanery.objects.create(diocese=cls.diocese_b, name="Deanery B1")
        cls.parish_a1 = Parish.objects.create(name="Parish A1", deanery=cls.deanery_a1)
        cls.parish_a2 = Parish.objects.create(name="Parish A2", deanery=cls.deanery_a2)
        cls.parish_b1 = Parish.objects.create(name="Parish B1", deanery=cls.deanery_b1)
        cls.user = User.objects.create_user("deanery@example.org", "StrongPass123!", first_name="Deanery", last_name="Admin")
        cls.membership = OrganizationMembership.objects.create(
            user=cls.user, scope_type=OrganizationMembership.DEANERY, deanery=cls.deanery_a1,
            permissions=["parish.view", "congregants.view"],
        )

    def test_deanery_membership_covers_only_its_parishes(self):
        visible = set(accessible_parishes(self.user).values_list("pk", flat=True))
        self.assertEqual(visible, {self.parish_a1.pk})
        self.assertTrue(can_access_parish(self.user, self.parish_a1))
        self.assertFalse(can_access_parish(self.user, self.parish_a2))
        self.assertFalse(can_access_parish(self.user, self.parish_b1))

    def test_hierarchical_membership_is_read_only_and_permission_specific(self):
        self.client.force_login(self.user)
        session = self.client.session
        session["parish_id"] = str(self.parish_a1.pk)
        session.save()
        response = self.client.get(reverse("core:parish"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.client.get(reverse("finance:dashboard")).status_code, 403)

    def test_deanery_member_cannot_select_sibling_or_foreign_parish(self):
        self.client.force_login(self.user)
        session = self.client.session
        session["parish_id"] = str(self.parish_a2.pk)
        session.save()
        response = self.client.get(reverse("core:parish"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.parish_a1.name)
        self.assertNotContains(response, self.parish_a2.name)

    def test_inactive_membership_revokes_scope(self):
        self.membership.is_active = False
        self.membership.save(update_fields=["is_active", "updated_at"])
        self.assertFalse(can_access_parish(self.user, self.parish_a1))

    def test_deanery_scope_cannot_fetch_sibling_records_in_any_application(self):
        from datetime import date
        from finance.models import FinanceAccount, FinanceCategory, FinanceTransaction
        from guilds.models import Guild
        from people.models import Congregant
        from sacraments.models import Baptism
        person = Congregant.objects.create(parish=self.parish_a2, first_name="Sibling", last_name="Secret")
        account = FinanceAccount.objects.create(parish=self.parish_a2, name="Sibling cash", opening_date=date(2026, 1, 1))
        category = FinanceCategory.objects.create(parish=self.parish_a2, name="Sibling income", kind="income")
        FinanceTransaction.objects.create(parish=self.parish_a2, account=account, category=category, kind="income", amount="123.45", description="Sibling secret transaction", date=date(2026, 1, 2))
        guild = Guild.objects.create(parish=self.parish_a2, name="Sibling secret guild")
        baptism = Baptism.objects.create(parish=self.parish_a2, congregant=person, date=date(2026, 1, 2), place="Secret", minister="Secret")
        self.membership.permissions = ["parish.view", "congregants.view", "finance.view", "sacraments.view", "guilds.view"]
        self.membership.save()
        self.client.force_login(self.user)
        session = self.client.session
        session["parish_id"] = str(self.parish_a1.pk)
        session.save()
        self.assertEqual(self.client.get(reverse("people:congregant_detail", args=[person.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("sacraments:baptism_detail", args=[baptism.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("guilds:detail", args=[guild.pk])).status_code, 404)
        finance_page = self.client.get(reverse("finance:cashbook"))
        self.assertEqual(finance_page.status_code, 200)
        self.assertNotContains(finance_page, "Sibling secret transaction")


class CrossTenantIntegrityTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        from datetime import date
        from finance.models import FinanceAccount, FinanceCategory, FinanceTransaction
        from guilds.models import Guild, GuildMembership
        from people.models import Congregant, Family, Section
        from sacraments.models import Baptism, Confirmation, Marriage
        cls.p1 = Parish.objects.create(name="Integrity Parish One")
        cls.p2 = Parish.objects.create(name="Integrity Parish Two")
        cls.person = Congregant.objects.create(parish=cls.p1, first_name="A", last_name="Person")
        cls.foreign_person = Congregant.objects.create(parish=cls.p2, first_name="B", last_name="Person")
        cls.account = FinanceAccount.objects.create(parish=cls.p1, name="Cash", opening_date=date(2026, 1, 1))
        cls.foreign_account = FinanceAccount.objects.create(parish=cls.p2, name="Other cash", opening_date=date(2026, 1, 1))
        cls.category = FinanceCategory.objects.create(parish=cls.p1, name="Offering", kind="income")
        cls.foreign_category = FinanceCategory.objects.create(parish=cls.p2, name="Other offering", kind="income")
        cls.family = Family.objects.create(parish=cls.p1, name="A family")
        cls.foreign_family = Family.objects.create(parish=cls.p2, name="B family")
        cls.section = Section.objects.create(parish=cls.p1, name="A section")
        cls.guild = Guild.objects.create(parish=cls.p1, name="A guild")
        cls.foreign_guild = Guild.objects.create(parish=cls.p2, name="B guild")

    def test_people_models_reject_foreign_parent_records(self):
        from django.core.exceptions import ValidationError
        from people.models import Congregant, Family, Section
        with self.assertRaises(ValidationError):
            Congregant.objects.create(parish=self.p1, first_name="Wrong", last_name="Family", family=self.foreign_family)
        with self.assertRaises(ValidationError):
            Family.objects.create(parish=self.p1, name="Wrong station", outstation=self.p2.outstations.create(name="B station"))
        with self.assertRaises(ValidationError):
            Section.objects.create(parish=self.p1, name="Wrong section", outstation=self.p2.outstations.create(name="B station 2"))

    def test_finance_rejects_cross_parish_account_category_and_person(self):
        from datetime import date
        from django.core.exceptions import ValidationError
        from finance.models import FinanceTransaction
        for account, category, person in (
            (self.foreign_account, self.category, self.person),
            (self.account, self.foreign_category, self.person),
            (self.account, self.category, self.foreign_person),
        ):
            with self.subTest(account=account.pk, category=category.pk, person=person.pk):
                with self.assertRaises(ValidationError):
                    FinanceTransaction.objects.create(
                        parish=self.p1, account=account, category=category, congregant=person,
                        kind="income", amount="10.00", description="cross tenant", date=date(2026, 1, 2),
                    )

    def test_sacraments_reject_foreign_congregants(self):
        from datetime import date
        from django.core.exceptions import ValidationError
        from sacraments.models import Baptism, Confirmation, Marriage
        with self.assertRaises(ValidationError):
            Baptism.objects.create(parish=self.p1, congregant=self.foreign_person, date=date(2026, 1, 1), place="X", minister="Y")
        with self.assertRaises(ValidationError):
            Confirmation.objects.create(parish=self.p1, congregant=self.foreign_person, date=date(2026, 1, 1), place="X", minister="Y")
        with self.assertRaises(ValidationError):
            Marriage.objects.create(parish=self.p1, groom=self.foreign_person, date=date(2026, 1, 1), place="X", minister="Y")

    def test_guilds_reject_foreign_parish_links(self):
        from datetime import date
        from django.core.exceptions import ValidationError
        from guilds.models import GuildMembership
        with self.assertRaises(ValidationError):
            GuildMembership.objects.create(parish=self.p1, guild=self.foreign_guild, congregant=self.person, joined_on=date(2026, 1, 1))
        with self.assertRaises(ValidationError):
            GuildMembership.objects.create(parish=self.p1, guild=self.guild, congregant=self.foreign_person, joined_on=date(2026, 1, 1))

    def test_deanery_membership_cannot_cross_into_sibling_or_other_diocese(self):
        diocese_a = Diocese.objects.create(name="Integrity Diocese A")
        diocese_b = Diocese.objects.create(name="Integrity Diocese B")
        deanery_a = Deanery.objects.create(diocese=diocese_a, name="Integrity Deanery A")
        deanery_a_sibling = Deanery.objects.create(diocese=diocese_a, name="Integrity Deanery A2")
        deanery_b = Deanery.objects.create(diocese=diocese_b, name="Integrity Deanery B")
        a = Parish.objects.create(name="A covered", deanery=deanery_a)
        sibling = Parish.objects.create(name="A sibling", deanery=deanery_a_sibling)
        foreign = Parish.objects.create(name="B foreign", deanery=deanery_b)
        user = User.objects.create_user("scope-check@example.org", "StrongPass123!", first_name="Scope", last_name="Check")
        OrganizationMembership.objects.create(user=user, scope_type=OrganizationMembership.DEANERY, deanery=deanery_a, permissions=["parish.view"])
        self.assertTrue(can_access_parish(user, a))
        self.assertFalse(can_access_parish(user, sibling))
        self.assertFalse(can_access_parish(user, foreign))

    def test_organization_membership_rejects_write_permissions(self):
        from django.core.exceptions import ValidationError
        diocese = Diocese.objects.create(name="Invalid Oversight Diocese")
        deanery = Deanery.objects.create(diocese=diocese, name="Invalid Oversight Deanery")
        user = User.objects.create_user("invalid-oversight@example.org", "StrongPass123!", first_name="Invalid", last_name="Oversight")
        with self.assertRaises(ValidationError):
            OrganizationMembership.objects.create(
                user=user, scope_type=OrganizationMembership.DEANERY, deanery=deanery,
                permissions=["finance.view", "finance.edit"],
            )

    def test_hierarchical_membership_is_read_only_even_with_write_code_in_legacy_role(self):
        from access_control.policies import has_permission
        diocese = Diocese.objects.create(name="Read only Diocese")
        deanery = Deanery.objects.create(diocese=diocese, name="Read only Deanery")
        parish = Parish.objects.create(name="Read only Parish", deanery=deanery)
        user = User.objects.create_user("readonly-scope@example.org", "StrongPass123!", first_name="Read", last_name="Only")
        OrganizationMembership.objects.create(
            user=user, scope_type=OrganizationMembership.DEANERY, deanery=deanery,
            permissions=["congregants.view", "finance.view"],
        )
        user.parish = parish
        user.oversight = True
        user.permission_codes = {"congregants.view", "finance.view"}
        self.assertTrue(has_permission(user, "congregants.view"))
        self.assertTrue(has_permission(user, "finance.view"))
        self.assertFalse(has_permission(user, "congregants.create"))
        self.assertFalse(has_permission(user, "finance.edit"))


    def test_many_to_many_links_cannot_cross_parish(self):
        from django.core.exceptions import ValidationError
        from accounts.models import ParishMembership
        from guilds.models import Guild
        from people.models import Congregant
        a = Parish.objects.create(name="M2M Parish A")
        b = Parish.objects.create(name="M2M Parish B")
        person = Congregant.objects.create(parish=b, first_name="Foreign", last_name="Advisor")
        guild = Guild.objects.create(parish=a, name="Local Guild")
        from django.db import transaction
        with self.assertRaises(ValidationError), transaction.atomic():
            guild.advisors.add(person)
        user = User.objects.create_user("m2m-user@example.org", "StrongPass123!", first_name="M2M", last_name="User", parish=a)
        station = a.outstations.create(name="Local Station")
        foreign_station = b.outstations.create(name="Foreign Station")
        user.outstations.add(station)
        with self.assertRaises(ValidationError), transaction.atomic():
            user.outstations.add(foreign_station)
        membership = ParishMembership.objects.get(user=user, parish=a)
        with self.assertRaises(ValidationError), transaction.atomic():
            membership.outstations.add(foreign_station)

    def test_diocese_overview_hides_metrics_without_each_permission(self):
        from datetime import date
        from finance.models import FinanceAccount, FinanceCategory, FinanceTransaction
        diocese = Diocese.objects.create(name="Restricted Metrics Diocese")
        deanery = Deanery.objects.create(diocese=diocese, name="Restricted Metrics Deanery")
        parish = Parish.objects.create(name="Restricted Metrics Parish", deanery=deanery)
        account = FinanceAccount.objects.create(parish=parish, name="Restricted cash", opening_date=date(2026, 1, 1))
        category = FinanceCategory.objects.create(parish=parish, name="Restricted income", kind="income")
        FinanceTransaction.objects.create(parish=parish, account=account, category=category, kind="income", amount="987.65", description="Confidential total", date=date.today())
        user = User.objects.create_user("metrics-scope@example.org", "StrongPass123!", first_name="Metrics", last_name="Scope")
        OrganizationMembership.objects.create(
            user=user, scope_type=OrganizationMembership.DEANERY, deanery=deanery,
            permissions=["parish.view"],
        )
        self.client.force_login(user)
        response = self.client.get(reverse("core:diocese"))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "987.65")
        self.assertContains(response, "—")
        self.assertNotContains(response, "View finances")

    def test_user_can_hold_memberships_in_multiple_parishes(self):
        from accounts.models import ParishMembership
        from accounts.models import Role
        a = Parish.objects.create(name="Multi Parish A")
        b = Parish.objects.create(name="Multi Parish B")
        user = User.objects.create_user("multi-parish@example.org", "StrongPass123!", first_name="Multi", last_name="Parish", parish=a)
        role = Role.objects.get(name="Parish Admin", parish=None)
        ParishMembership.objects.create(user=user, parish=b, role=role)
        self.assertEqual(user.memberships.filter(is_active=True).count(), 2)
