from datetime import datetime, timezone
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from accounts.models import ParishMembership, Role, User
from core.models import Diocese, Deanery, Parish, Outstation
from meetings.models import Meeting, MeetingAttendance, Resolution, ActionItem
from people.models import Congregant

class MeetingModelTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.diocese = Diocese.objects.create(name="Meeting Diocese")
        cls.deanery = Deanery.objects.create(diocese=cls.diocese, name="Meeting Deanery")
        cls.parish = Parish.objects.create(name="Meeting Parish", deanery=cls.deanery)
        cls.other = Parish.objects.create(name="Other Meeting Parish", deanery=cls.deanery)
        cls.station = Outstation.objects.create(parish=cls.parish, name="Meeting Outstation")
        cls.person = Congregant.objects.create(parish=cls.parish, outstation=cls.station, first_name="Test", last_name="Member")
        cls.foreign = Congregant.objects.create(parish=cls.other, first_name="Other", last_name="Member")
        cls.meeting = Meeting.objects.create(title="Parish Council", scope_type=Meeting.PARISH, parish=cls.parish, starts_at=datetime(2026, 12, 22, 10, 0, tzinfo=timezone.utc))

    def test_meeting_requires_exactly_one_matching_scope(self):
        with self.assertRaises(ValidationError):
            Meeting.objects.create(title="Invalid", scope_type=Meeting.PARISH, parish=self.parish, diocese=self.diocese, starts_at=datetime(2026,12,22,10,0,tzinfo=timezone.utc))

    def test_attendance_rejects_person_from_another_parish(self):
        with self.assertRaises(ValidationError):
            MeetingAttendance.objects.create(meeting=self.meeting, congregant=self.foreign)

    def test_action_resolution_must_belong_to_same_meeting(self):
        other_meeting = Meeting.objects.create(title="Other", scope_type=Meeting.PARISH, parish=self.parish, starts_at=datetime(2026,12,23,10,0,tzinfo=timezone.utc))
        resolution = Resolution.objects.create(meeting=other_meeting, reference="R-001", title="Test", decision="Test decision")
        with self.assertRaises(ValidationError):
            ActionItem.objects.create(meeting=self.meeting, resolution=resolution, title="Invalid link")

    def test_resolution_reference_unique_per_meeting(self):
        Resolution.objects.create(meeting=self.meeting, reference="R-001", title="First", decision="First decision")
        with self.assertRaises(Exception):
            Resolution.objects.create(meeting=self.meeting, reference="R-001", title="Duplicate", decision="Duplicate decision")

class MeetingPermissionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.parish = Parish.objects.create(name="Permission Meeting Parish")
        cls.role = Role.objects.create(parish=cls.parish, name="Meeting Secretary", description="Meeting access", permissions=["meetings.view", "meetings.create", "meetings.edit"])
        cls.user = User.objects.create_user("meeting-secretary@example.org", "StrongPass123!", first_name="Meeting", last_name="Secretary", parish=cls.parish, role=cls.role)
        cls.meeting = Meeting.objects.create(title="Private parish meeting", scope_type=Meeting.PARISH, parish=cls.parish, starts_at=datetime(2026,12,22,10,0,tzinfo=timezone.utc))

    def test_authorized_secretary_can_open_meeting(self):
        self.client.force_login(self.user)
        session = self.client.session; session["parish_id"] = str(self.parish.pk); session.save()
        response = self.client.get(reverse("meetings:detail", args=[self.meeting.pk]))
        self.assertEqual(response.status_code, 200)

    def test_meeting_permissions_are_required(self):
        self.role.permissions = ["meetings.view"]
        self.role.save()
        self.client.force_login(self.user)
        session = self.client.session; session["parish_id"] = str(self.parish.pk); session.save()
        self.assertEqual(self.client.post(reverse("meetings:agenda_add", args=[self.meeting.pk]), {}).status_code, 403)

    def test_meeting_list_does_not_leak_other_membership_without_module_permission(self):
        other = Parish.objects.create(name="Second membership parish")
        other_role = Role.objects.create(parish=other, name="No meeting access", permissions=["congregants.view"])
        ParishMembership.objects.create(user=self.user, parish=other, role=other_role)
        foreign_meeting = Meeting.objects.create(title="Restricted second parish meeting", scope_type=Meeting.PARISH, parish=other, starts_at=datetime(2026,12,23,10,0,tzinfo=timezone.utc))
        self.client.force_login(self.user)
        session = self.client.session; session["parish_id"] = str(self.parish.pk); session.save()
        response = self.client.get(reverse("meetings:list"))
        self.assertContains(response, self.meeting.title)
        self.assertNotContains(response, foreign_meeting.title)
