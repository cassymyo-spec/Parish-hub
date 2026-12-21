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

    def test_user_without_reports_permission_is_forbidden(self):
        user = User.objects.create_user("no-access@example.org", "StrongPass123!")
        self.client.force_login(user)
        self.assertEqual(self.client.get(reverse("institutional_intelligence:dashboard")).status_code, 403)
