from datetime import timedelta

from django.test import TestCase
from django.utils import timezone

from core.models import Parish
from institutional_intelligence.services.membership_history import build_membership_history
from people.models import Congregant, MembershipEvent


class MembershipHistoryTests(TestCase):
    def setUp(self):
        self.parish = Parish.objects.create(name="History Parish")
        self.other_parish = Parish.objects.create(name="Other History Parish")

    def test_registration_and_status_changes_are_recorded(self):
        person = Congregant.objects.create(
            parish=self.parish,
            first_name="Tariro",
            last_name="Moyo",
            status="active",
        )
        person.status = "moved"
        person.save()

        events = MembershipEvent.objects.filter(congregant_ref=person.pk).order_by("created_at")
        self.assertEqual(events.count(), 2)
        self.assertEqual(events[0].event_type, MembershipEvent.REGISTERED)
        self.assertEqual(events[0].to_status, "active")
        self.assertEqual(events[1].event_type, MembershipEvent.STATUS_CHANGED)
        self.assertEqual(events[1].from_status, "active")
        self.assertEqual(events[1].to_status, "moved")

    def test_growth_metrics_are_limited_to_supplied_parishes(self):
        Congregant.objects.create(parish=self.parish, first_name="Local", last_name="Member", status="active")
        Congregant.objects.create(parish=self.other_parish, first_name="Outside", last_name="Member", status="active")
        today = timezone.localdate()
        history = build_membership_history(Parish.objects.filter(pk=self.parish.pk), today, today)
        self.assertEqual(history["summary"]["registrations"], 1)
        self.assertEqual(history["summary"]["net_active_change"], 1)

    def test_reactivation_increases_active_membership(self):
        person = Congregant.objects.create(parish=self.parish, first_name="Returned", last_name="Member", status="moved")
        person.status = "active"
        person.save()
        today = timezone.localdate()
        history = build_membership_history(Parish.objects.filter(pk=self.parish.pk), today, today)
        self.assertEqual(history["summary"]["reactivated"], 1)
        self.assertEqual(history["summary"]["net_active_change"], 1)

    def test_active_snapshot_uses_latest_recorded_status(self):
        person = Congregant.objects.create(parish=self.parish, first_name="Snapshot", last_name="Member", status="active")
        person.status = "deceased"
        person.save()
        today = timezone.localdate()
        tomorrow = today + timedelta(days=1)
        history = build_membership_history(Parish.objects.filter(pk=self.parish.pk), tomorrow, tomorrow)
        self.assertTrue(history["snapshots_available"])
        self.assertEqual(history["start_active"], 0)
        self.assertEqual(history["end_active"], 0)

    def test_removal_event_keeps_deleted_member_out_of_later_snapshots(self):
        person = Congregant.objects.create(parish=self.parish, first_name="Removed", last_name="Member", status="active")
        member_ref = person.pk
        person.delete()
        today = timezone.localdate()
        tomorrow = today + timedelta(days=1)
        history = build_membership_history(Parish.objects.filter(pk=self.parish.pk), tomorrow, tomorrow)
        self.assertEqual(history["end_active"], 0)
        removal = MembershipEvent.objects.get(congregant_ref=member_ref, event_type=MembershipEvent.REMOVED)
        self.assertEqual(removal.congregant_ref, member_ref)
