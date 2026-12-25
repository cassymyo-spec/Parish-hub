from datetime import date

from django.test import TestCase
from django.urls import reverse

from accounts.models import Role, User
from core.models import Deanery, Diocese, Outstation, Parish
from governance.models import LeadershipCommittee
from meetings.models import ActionItem, Meeting, MeetingAttendance, Resolution
from people.models import Congregant


class RegressionTests(TestCase):
    def setUp(self):
        self.diocese = Diocese.objects.create(name="D")
        self.deanery = Deanery.objects.create(name="N", diocese=self.diocese)
        self.parish = Parish.objects.create(name="P", deanery=self.deanery)
        self.station = Outstation.objects.create(parish=self.parish, name="S")
        self.boss = User.objects.create_superuser("r@x.org", "Pass12345!x", first_name="R", last_name="R")
        self.admin = User.objects.create_user("a@x.org", "Pass12345!x", parish=self.parish,
                                              role=Role.objects.get(name="Parish Admin"), first_name="A", last_name="A")

    def test_new_records_keep_the_chosen_scope(self):
        for user in (self.admin, self.boss):
            self.client.force_login(user)
            self.client.post(reverse("meetings:create"), {
                "title": user.email, "scope_type": "outstation", "outstation": self.station.pk,
                "starts_at": "2026-12-30T10:00",
            })
            self.assertEqual(Meeting.objects.get(title=user.email).outstation, self.station)

    def test_meeting_records_save_and_duplicates_do_not_crash(self):
        self.client.force_login(self.admin)
        meeting = Meeting.objects.create(title="M", scope_type="parish", parish=self.parish, starts_at="2026-12-30T10:00Z")
        person = Congregant.objects.create(parish=self.parish, first_name="T", last_name="M")
        url = lambda name: reverse(f"meetings:{name}", args=[meeting.pk])
        for _ in range(2):
            self.assertEqual(self.client.post(url("attendance_add"), {"congregant": person.pk, "status": "present"}).status_code, 302)
            data = {"reference": "R1", "title": "t", "decision": "d", "outcome": "passed"}
            self.assertEqual(self.client.post(url("resolution_add"), data).status_code, 302)
        self.assertEqual((MeetingAttendance.objects.count(), Resolution.objects.count()), (1, 1))
        self.client.post(url("action_add"), {"title": "a", "status": "pending", "resolution": Resolution.objects.get().pk})
        self.assertEqual(ActionItem.objects.count(), 1)

    def test_committees(self):
        self.client.force_login(self.boss)
        data = {"name": "C", "scope_type": "deanery", "deanery": self.deanery.pk, "term_start": date(2026, 1, 1)}
        self.assertEqual(self.client.post(reverse("governance:create"), data).status_code, 302)
        self.assertContains(self.client.post(reverse("governance:create"), data), "already an active committee")
        self.assertEqual(LeadershipCommittee.objects.count(), 1)

    def test_csv_header_is_on_its_own_line(self):
        self.client.force_login(self.admin)
        response = self.client.get(reverse("finance:report_csv"))
        self.assertTrue(response.content.startswith(b"Date,Type,"))
        self.assertIn(b"Amount\r\n", response.content)
