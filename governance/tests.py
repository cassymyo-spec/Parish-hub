from datetime import date
from django.core.exceptions import ValidationError
from django.test import TestCase
from core.models import Diocese, Deanery, Parish, Outstation
from people.models import Congregant
from .models import GovernanceSettings, LeadershipAppointment, LeadershipCommittee

class LeadershipGovernanceTests(TestCase):
    def setUp(self):
        self.diocese = Diocese.objects.create(name="Test Diocese")
        self.deanery = Deanery.objects.create(diocese=self.diocese, name="Test Deanery")
        self.parish = Parish.objects.create(name="Test Parish", deanery=self.deanery)
        self.outstation = Outstation.objects.create(parish=self.parish, name="Test Outstation")
        self.person = Congregant.objects.create(parish=self.parish, outstation=self.outstation, first_name="Jane", last_name="Doe")

    def test_default_tenure_is_four_years(self):
        settings = GovernanceSettings.load()
        self.assertEqual(settings.tenure_years, 4)
        committee = LeadershipCommittee.objects.create(scope_type="parish", parish=self.parish, term_start=date(2026, 1, 1))
        self.assertEqual(committee.tenure_years, 4)
        self.assertEqual(committee.term_end, date(2030, 1, 1))

    def test_configured_tenure_applies_to_new_committees(self):
        settings = GovernanceSettings.load()
        settings.tenure_years = 3
        settings.save()
        committee = LeadershipCommittee.objects.create(scope_type="parish", parish=self.parish, term_start=date(2026, 1, 1))
        self.assertEqual(committee.term_end, date(2029, 1, 1))

    def test_existing_committee_term_is_not_changed_by_policy_update(self):
        committee = LeadershipCommittee.objects.create(scope_type="parish", parish=self.parish, term_start=date(2026, 1, 1))
        settings = GovernanceSettings.load()
        settings.tenure_years = 5
        settings.save()
        committee.refresh_from_db()
        self.assertEqual(committee.term_end, date(2030, 1, 1))

    def test_person_must_belong_to_committee_scope(self):
        other_diocese = Diocese.objects.create(name="Other Diocese")
        other_deanery = Deanery.objects.create(diocese=other_diocese, name="Other Deanery")
        other_parish = Parish.objects.create(name="Other Parish", deanery=other_deanery)
        other_person = Congregant.objects.create(parish=other_parish, first_name="John", last_name="Smith")
        committee = LeadershipCommittee.objects.create(scope_type="parish", parish=self.parish)
        with self.assertRaises(ValidationError):
            LeadershipAppointment.objects.create(committee=committee, congregant=other_person, position=LeadershipAppointment.CHAIRMAN)

    def test_only_one_active_committee_per_scope(self):
        LeadershipCommittee.objects.create(scope_type="parish", parish=self.parish)
        with self.assertRaises(ValidationError):
            LeadershipCommittee.objects.create(scope_type="parish", parish=self.parish)

    def test_committee_member_position_can_have_multiple_people(self):
        second = Congregant.objects.create(parish=self.parish, first_name="John", last_name="Smith")
        committee = LeadershipCommittee.objects.create(scope_type="parish", parish=self.parish)
        LeadershipAppointment.objects.create(committee=committee, congregant=self.person, position=LeadershipAppointment.MEMBER)
        LeadershipAppointment.objects.create(committee=committee, congregant=second, position=LeadershipAppointment.MEMBER)
        self.assertEqual(committee.appointments.count(), 2)

    def test_appointment_date_must_fall_within_committee_term(self):
        committee = LeadershipCommittee.objects.create(scope_type="parish", parish=self.parish, term_start=date(2026, 1, 1))
        with self.assertRaises(ValidationError):
            LeadershipAppointment.objects.create(committee=committee, congregant=self.person, position=LeadershipAppointment.CHAIRMAN, appointed_on=date(2025, 12, 31))

    def test_completed_committee_rejects_new_appointments(self):
        committee = LeadershipCommittee.objects.create(scope_type="parish", parish=self.parish, term_start=date(2026, 1, 1))
        committee.status = LeadershipCommittee.COMPLETED
        committee.save(update_fields=["status", "updated_at"])
        self.assertIsNotNone(committee.completed_on)
        with self.assertRaises(ValidationError):
            LeadershipAppointment.objects.create(committee=committee, congregant=self.person, position=LeadershipAppointment.CHAIRMAN, appointed_on=date(2026, 1, 1))

    def test_governance_settings_is_singleton_and_validated(self):
        settings = GovernanceSettings.load()
        settings.tenure_years = 13
        with self.assertRaises(ValidationError):
            settings.save()
