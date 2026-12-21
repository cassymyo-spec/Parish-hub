from datetime import date

from django.test import TestCase
from django.urls import reverse

from accounts.models import OrganizationMembership, User
from core.models import Deanery, Diocese, Outstation, Parish
from people.models import Congregant


class InstitutionalOverviewTests(TestCase):
    def setUp(self):
        self.diocese = Diocese.objects.create(name="Test Diocese")
        self.deanery = Deanery.objects.create(diocese=self.diocese, name="Test Deanery")
        self.parish = Parish.objects.create(name="Test Parish", deanery=self.deanery)
        self.station = Outstation.objects.create(parish=self.parish, name="Test Outstation")
        self.user = User.objects.create_user("oversight@example.org", "StrongPass123!", first_name="Test", last_name="User")
        OrganizationMembership.objects.create(
            user=self.user, scope_type=OrganizationMembership.DEANERY,
            deanery=self.deanery, permissions=["reports.view"],
        )
        # Oversight users select a parish context without creating a direct
        # ParishMembership; their reporting permission is inherited from the
        # active organisational membership.
        User.objects.filter(pk=self.user.pk).update(parish=self.parish)
        self.user.refresh_from_db()
        Congregant.objects.create(parish=self.parish, outstation=self.station, first_name="Active", last_name="Member", status="active", gender="F", date_of_birth=date(1990, 1, 1))
        Congregant.objects.create(parish=self.parish, first_name="Moved", last_name="Member", status="moved")

    def test_overview_is_available_to_authorised_hierarchical_user(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse("institutional_intelligence:dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["membership"]["registered"], 2)
        self.assertEqual(response.context["membership"]["active"], 1)
        self.assertEqual(response.context["unassigned_outstation_members"], 1)

    def test_overview_does_not_expose_unrelated_parish(self):
        other = Parish.objects.create(name="Unrelated Parish")
        Congregant.objects.create(parish=other, first_name="Hidden", last_name="Person")
        self.client.force_login(self.user)
        response = self.client.get(reverse("institutional_intelligence:dashboard"))
        self.assertEqual(response.context["membership"]["registered"], 2)
        self.assertNotContains(response, "Unrelated Parish")
        self.assertNotIn("Unrelated Parish", {row["name"] for row in response.context["comparisons"]["rows"]})

    def test_user_without_reports_permission_is_forbidden(self):
        user = User.objects.create_user("no-access@example.org", "StrongPass123!")
        self.client.force_login(user)
        self.assertEqual(self.client.get(reverse("institutional_intelligence:dashboard")).status_code, 403)

    def test_deanery_scope_compares_accessible_parishes(self):
        second_parish = Parish.objects.create(name="Second Parish", deanery=self.deanery)
        Congregant.objects.create(
            parish=second_parish, first_name="New", last_name="Member",
            status="active", gender="M",
        )
        self.client.force_login(self.user)
        response = self.client.get(
            reverse("institutional_intelligence:dashboard"),
            {"deanery": str(self.deanery.pk)},
        )
        self.assertEqual(response.status_code, 200)
        comparisons = response.context["comparisons"]
        self.assertEqual(comparisons["level"], "parish")
        self.assertEqual(comparisons["total_entities"], 2)
        self.assertEqual(
            [(row["name"], row["registered"]) for row in comparisons["rows"]],
            [("Test Parish", 2), ("Second Parish", 1)],
        )

    def test_accessible_multiple_dioceses_are_compared_at_diocese_level(self):
        second_diocese = Diocese.objects.create(name="Second Diocese")
        second_deanery = Deanery.objects.create(diocese=second_diocese, name="Second Deanery")
        second_parish = Parish.objects.create(name="Second Diocese Parish", deanery=second_deanery)
        Congregant.objects.create(
            parish=second_parish, first_name="Diocesan", last_name="Member",
            status="active", gender="F",
        )
        OrganizationMembership.objects.create(
            user=self.user, scope_type=OrganizationMembership.DIOCESE,
            diocese=second_diocese, permissions=["reports.view"],
        )
        self.client.force_login(self.user)
        response = self.client.get(reverse("institutional_intelligence:dashboard"))
        self.assertEqual(response.status_code, 200)
        comparisons = response.context["comparisons"]
        self.assertEqual(comparisons["level"], "diocese")
        self.assertEqual(comparisons["total_entities"], 2)
        self.assertEqual(
            {row["name"] for row in comparisons["rows"]},
            {"Test Diocese", "Second Diocese"},
        )

    def test_parish_scope_compares_all_peer_outstations(self):
        second_station = Outstation.objects.create(parish=self.parish, name="Second Outstation")
        Congregant.objects.create(
            parish=self.parish, outstation=second_station,
            first_name="Station", last_name="Member", status="active", gender="F",
        )
        self.client.force_login(self.user)
        response = self.client.get(
            reverse("institutional_intelligence:dashboard"),
            {"parish": str(self.parish.pk), "outstation": str(self.station.pk)},
        )
        self.assertEqual(response.status_code, 200)
        comparisons = response.context["comparisons"]
        self.assertEqual(comparisons["level"], "outstation")
        self.assertEqual(comparisons["total_entities"], 2)
        self.assertEqual({row["name"] for row in comparisons["rows"]}, {"Test Outstation", "Second Outstation"})

    def test_financial_intelligence_requires_finance_view_permission(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse("institutional_intelligence:dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.context["financial_intelligence"]["available"])

    def test_financial_intelligence_is_available_with_finance_view_permission(self):
        membership = OrganizationMembership.objects.get(user=self.user)
        membership.permissions = ["reports.view", "finance.view"]
        membership.save(update_fields=["permissions"])
        self.client.force_login(self.user)
        response = self.client.get(reverse("institutional_intelligence:dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["financial_intelligence"]["available"])
