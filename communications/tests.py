from django.test import TestCase
from django.core.exceptions import ValidationError
from django.contrib.auth import get_user_model
from django.utils import timezone
from datetime import timedelta
from core.models import Diocese, Deanery, Parish, Outstation
from accounts.models import Role, ParishMembership
from .models import Announcement, Notification
from .views import _recipients

User = get_user_model()

class CommunicationsModelTests(TestCase):
    def setUp(self):
        self.diocese = Diocese.objects.create(name="Test Diocese")
        self.deanery = Deanery.objects.create(name="Test Deanery", diocese=self.diocese)
        self.parish = Parish.objects.create(name="Test Parish", deanery=self.deanery)
        self.station = Outstation.objects.create(name="Test Outstation", parish=self.parish)
        self.user = User.objects.create_user(email="member@example.com", password="LongPassword123!", first_name="Test", last_name="Member", parish=self.parish)
        self.membership = ParishMembership.objects.get(user=self.user, parish=self.parish)

    def test_announcement_requires_exactly_one_scope(self):
        item = Announcement(title="Notice", body="Body", scope_type=Announcement.PARISH, parish=self.parish, diocese=self.diocese)
        with self.assertRaises(ValidationError): item.save()

    def test_parish_announcement_targets_active_parish_users(self):
        item = Announcement.objects.create(title="Notice", body="Body", scope_type=Announcement.PARISH, parish=self.parish, created_by=self.user)
        self.assertEqual(set(_recipients(item)), {self.user.pk})

    def test_outstation_announcement_targets_assigned_members_only(self):
        item = Announcement.objects.create(title="Notice", body="Body", scope_type=Announcement.OUTSTATION, outstation=self.station, created_by=self.user)
        self.assertEqual(_recipients(item), {})
        self.membership.outstations.add(self.station)
        self.assertEqual(set(_recipients(item)), {self.user.pk})

    def test_notification_cannot_be_duplicated(self):
        item = Announcement.objects.create(title="Notice", body="Body", scope_type=Announcement.PARISH, parish=self.parish, created_by=self.user)
        Notification.objects.create(announcement=item, recipient=self.user)
        from django.db import IntegrityError, transaction
        with self.assertRaises(IntegrityError):
            with transaction.atomic(): Notification.objects.create(announcement=item, recipient=self.user)
