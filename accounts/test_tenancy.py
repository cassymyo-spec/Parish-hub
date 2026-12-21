from django.test import TestCase
from django.urls import reverse

from accounts.models import ParishMembership, Role, User
from core.models import Parish
from people.models import Congregant


class TenancyTests(TestCase):
    def setUp(self):
        self.a, self.b = Parish.objects.create(name="A"), Parish.objects.create(name="B")
        self.admin = Role.objects.get(name="Parish Admin")
        self.user = User.objects.create_user("p@x.org", "Pass12345!x", parish=self.a, role=self.admin, first_name="P", last_name="Q")
        self.other = Congregant.objects.create(parish=self.b, first_name="Zed", last_name="Other")
        self.client.force_login(self.user)

    def switch(self, parish):
        self.client.post(reverse("accounts:switch_parish"), {"parish": parish.pk})

    def detail(self):
        return self.client.get(reverse("people:congregant_detail", args=[self.other.pk]))

    def test_cannot_reach_or_switch_to_another_parish(self):
        self.switch(self.b)
        self.assertEqual(self.detail().status_code, 404)

    def test_member_of_two_parishes_switches_with_that_parish_role(self):
        ParishMembership.objects.create(user=self.user, parish=self.b, role=Role.objects.get(name="Read only"))
        self.assertEqual(self.detail().status_code, 404)
        self.switch(self.b)
        self.assertEqual(self.detail().status_code, 200)
        self.assertEqual(self.client.get(reverse("accounts:user_list")).status_code, 403)

    def test_diocese_page_needs_oversight(self):
        self.assertEqual(self.client.get(reverse("core:diocese")).status_code, 403)

    def test_parish_admin_cannot_open_platform_settings(self):
        self.assertEqual(self.client.get(reverse("core:settings")).status_code, 403)
