from datetime import date, timedelta

from django.test import TestCase
from django.urls import reverse

from accounts.models import Role, User
from core.models import Diocese, Outstation, Parish
from people.models import Congregant, Family, Section
from sacraments.models import Baptism, Confirmation, Marriage

HX = {"HTTP_HX_REQUEST": "true"}


class Base(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.parish = Parish.objects.create(name="St Paul's", diocese=Diocese.objects.create(name="Mutare"))
        cls.other_parish = Parish.objects.create(name="Other")
        cls.bvi = Outstation.objects.create(parish=cls.parish, name="Bvirindi")
        cls.luke = Outstation.objects.create(parish=cls.parish, name="St Luke")

        def make(email, role, outs=()):
            u = User.objects.create_user(email, "pw-Strong-123", first_name="T", last_name=role, parish=cls.parish, role=Role.objects.get(name=role))
            u.outstations.set(outs)
            return u

        cls.admin = make("a@t.test", "Parish Admin")
        cls.readonly = make("r@t.test", "Read only")
        cls.leader = make("l@t.test", "Outstation Leader", [cls.bvi])
        cls.section = Section.objects.create(parish=cls.parish, name="St Anne", outstation=cls.bvi)
        cls.family = Family.objects.create(parish=cls.parish, name="Chari", outstation=cls.bvi, section=cls.section)
        cls.edmore = cls.person("Edmore", "Chari", cls.bvi, family=cls.family, relationship="head", gender="M")
        cls.nomsa = cls.person("Nomsa", "Nyathi", cls.luke, gender="F")

    @classmethod
    def person(cls, first, last, station=None, **kw):
        return Congregant.objects.create(parish=cls.parish, first_name=first, last_name=last, outstation=station, **kw)

    def login(self, user):
        self.client.force_login(user)


class CongregantTests(Base):
    def test_create_via_modal(self):
        self.login(self.admin)
        resp = self.client.post(reverse("people:congregant_create"), {
            "first_name": "Kudzai", "last_name": "Chari", "gender": "F", "status": "active",
            "family": self.family.pk, "relationship": "child", "outstation": self.bvi.pk,
        }, **HX)
        self.assertEqual(resp.status_code, 204)
        c = Congregant.objects.get(first_name="Kudzai")
        self.assertEqual(c.parish, self.parish)

    def test_future_birth_date_rejected(self):
        self.login(self.admin)
        resp = self.client.post(reverse("people:congregant_create"), {
            "first_name": "X", "last_name": "Y", "status": "active", "date_of_birth": (date.today() + timedelta(days=3)).isoformat(),
        }, **HX)
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "cannot be in the future")

    def test_only_one_head_per_family(self):
        self.login(self.admin)
        resp = self.client.post(reverse("people:congregant_create"), {
            "first_name": "Second", "last_name": "Chari", "status": "active", "family": self.family.pk, "relationship": "head",
        }, **HX)
        self.assertContains(resp, "already head of this family")

    def test_read_only_can_list_but_not_create(self):
        self.login(self.readonly)
        self.assertEqual(self.client.get(reverse("people:congregant_list")).status_code, 200)
        self.assertEqual(self.client.get(reverse("people:congregant_create")).status_code, 403)
        self.assertEqual(self.client.post(reverse("people:congregant_delete", args=[self.edmore.pk])).status_code, 403)

    def test_outstation_leader_only_sees_own_outstation(self):
        self.login(self.leader)
        html = self.client.get(reverse("people:congregant_list")).content.decode()
        self.assertIn("Edmore", html)
        self.assertNotIn("Nomsa", html)
        self.assertEqual(self.client.get(reverse("people:congregant_detail", args=[self.nomsa.pk]), **HX).status_code, 404)

    def test_other_parish_records_are_invisible(self):
        stranger = Congregant.objects.create(parish=self.other_parish, first_name="Out", last_name="Sider")
        self.login(self.admin)
        self.assertEqual(self.client.get(reverse("people:congregant_detail", args=[stranger.pk]), **HX).status_code, 404)

    def test_search_and_sacrament_filter(self):
        Baptism.objects.create(parish=self.parish, congregant=self.edmore, date=date(1970, 1, 1), place="P", minister="Fr")
        self.login(self.admin)
        url = reverse("people:congregant_list")
        html = self.client.get(url, {"q": "nyathi"}, HTTP_HX_REQUEST="true", HTTP_HX_TARGET="crud-list").content.decode()
        self.assertIn("Nomsa", html)
        self.assertNotIn("Edmore", html)
        html = self.client.get(url, {"sacrament": "baptised"}, HTTP_HX_REQUEST="true", HTTP_HX_TARGET="crud-list").content.decode()
        self.assertIn("Edmore", html)
        self.assertNotIn("Nomsa", html)

    def test_cannot_delete_person_with_sacrament(self):
        Baptism.objects.create(parish=self.parish, congregant=self.edmore, date=date(1970, 1, 1), place="P", minister="Fr")
        self.login(self.admin)
        self.client.post(reverse("people:congregant_delete", args=[self.edmore.pk]), **HX)
        self.assertTrue(Congregant.objects.filter(pk=self.edmore.pk).exists())

    def test_family_add_member_prefills(self):
        self.login(self.admin)
        html = self.client.get(reverse("people:congregant_create"), {"family": self.family.pk}, **HX).content.decode()
        self.assertIn('value="Chari"', html)

    def test_duplicate_section_name_rejected(self):
        self.login(self.admin)
        resp = self.client.post(reverse("people:section_create"), {"name": "st anne"}, **HX)
        self.assertContains(resp, "already exists")

    def test_deleting_family_keeps_members(self):
        self.login(self.admin)
        self.client.post(reverse("people:family_delete", args=[self.family.pk]), **HX)
        self.edmore.refresh_from_db()
        self.assertIsNone(self.edmore.family)


class SacramentTests(Base):
    def baptise(self, person, **extra):
        data = {"congregant": person.pk, "date": "2020-05-01", "place": "St Paul's", "minister": "Fr Moyo"}
        data.update(extra)
        return self.client.post(reverse("sacraments:baptism_create"), data, **HX)

    def test_baptism_gets_sequential_certificate_numbers(self):
        self.login(self.admin)
        self.assertEqual(self.baptise(self.edmore).status_code, 204)
        self.assertEqual(self.baptise(self.nomsa).status_code, 204)
        numbers = sorted(Baptism.objects.values_list("certificate_no", flat=True))
        self.assertEqual(numbers, ["BAP-2020-0001", "BAP-2020-0002"])

    def test_person_cannot_be_baptised_twice(self):
        self.login(self.admin)
        self.baptise(self.edmore)
        resp = self.baptise(self.edmore)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(Baptism.objects.filter(congregant=self.edmore).count(), 1)

    def test_baptism_before_birth_rejected(self):
        Congregant.objects.filter(pk=self.edmore.pk).update(date_of_birth=date(2021, 1, 1))
        self.login(self.admin)
        self.assertContains(self.baptise(self.edmore), "before the date of birth")

    def test_future_date_rejected(self):
        self.login(self.admin)
        self.assertContains(self.baptise(self.edmore, date=(date.today() + timedelta(days=2)).isoformat()), "cannot be in the future")

    def test_confirmation_requires_baptism_and_order(self):
        self.login(self.admin)
        url = reverse("sacraments:confirmation_create")
        resp = self.client.post(url, {"congregant": self.edmore.pk, "date": "2021-01-01", "place": "P", "minister": "Bp"}, **HX)
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(Confirmation.objects.exists())
        self.baptise(self.edmore)
        resp = self.client.post(url, {"congregant": self.edmore.pk, "date": "2019-01-01", "place": "P", "minister": "Bp"}, **HX)
        self.assertContains(resp, "before baptism")
        resp = self.client.post(url, {"congregant": self.edmore.pk, "date": "2021-01-01", "place": "P", "minister": "Bp"}, **HX)
        self.assertEqual(resp.status_code, 204)
        self.assertTrue(Confirmation.objects.get().certificate_no.startswith("CON-2021-"))

    def test_marriage_with_outside_spouse(self):
        self.login(self.admin)
        resp = self.client.post(reverse("sacraments:marriage_create"), {
            "groom": self.edmore.pk, "bride_name": "Visitor Smith", "date": "2022-08-01", "place": "P", "minister": "Fr",
        }, **HX)
        self.assertEqual(resp.status_code, 204)
        m = Marriage.objects.get()
        self.assertEqual((m.groom_name, m.bride_name), ("Edmore Chari", "Visitor Smith"))

    def test_marriage_needs_both_spouses(self):
        self.login(self.admin)
        resp = self.client.post(reverse("sacraments:marriage_create"), {"groom": self.edmore.pk, "date": "2022-08-01", "place": "P", "minister": "Fr"}, **HX)
        self.assertContains(resp, "Choose the bride")

    def test_certificate_page_renders_and_is_logged(self):
        self.login(self.admin)
        self.baptise(self.edmore)
        b = Baptism.objects.get()
        resp = self.client.get(reverse("sacraments:certificate", args=["baptism", b.pk]))
        self.assertContains(resp, "Certificate of Baptism")
        self.assertContains(resp, "Edmore Chari")
        from accounts.models import ActivityLog
        self.assertTrue(ActivityLog.objects.filter(action="printed", target_label=b.certificate_no).exists())

    def test_certificate_unknown_kind_404_and_scoped(self):
        self.login(self.admin)
        self.assertEqual(self.client.get(reverse("sacraments:certificate", args=["funeral", self.edmore.pk])).status_code, 404)

    def test_outstation_leader_cannot_open_other_outstation_certificate(self):
        self.login(self.admin)
        self.baptise(self.nomsa)
        b = Baptism.objects.get()
        self.login(self.leader)
        self.assertEqual(self.client.get(reverse("sacraments:certificate", args=["baptism", b.pk])).status_code, 404)

    def test_form_only_lists_unbaptised_people(self):
        self.login(self.admin)
        self.baptise(self.edmore)
        html = self.client.get(reverse("sacraments:baptism_create"), **HX).content.decode()
        self.assertIn("data-lookup", html)
        self.assertNotIn("Edmore Chari", html)
        resp = self.client.get(reverse("people:congregant_lookup"), {"scope": "unbaptised", "q": ""})
        labels = [row["label"] for row in resp.json()["results"]]
        self.assertTrue(any("Nomsa Nyathi" in label for label in labels))
        self.assertFalse(any("Edmore Chari" in label for label in labels))

    def test_tabs_and_nav(self):
        self.login(self.admin)
        html = self.client.get(reverse("sacraments:marriage_list")).content.decode()
        self.assertIn("Baptisms", html)
        self.assertIn("Confirmations", html)
        sidebar = html.split('<nav class="nav"')[1].split("</nav>")[0]
        self.assertIn(">Sacraments<", sidebar)


def members_data(rows, initial=0, existing=()):
    data = {"members-TOTAL_FORMS": len(rows), "members-INITIAL_FORMS": initial, "members-MIN_NUM_FORMS": 0, "members-MAX_NUM_FORMS": 1000}
    for i, row in enumerate(rows):
        for key, value in row.items():
            data[f"members-{i}-{key}"] = value
    return data


class FamilyWithMembersTests(Base):
    def post_family(self, rows, **extra):
        data = {"name": "Mutasa", "outstation": self.bvi.pk, "section": "", "address": "Bvirindi", "phone": ""}
        data.update(extra)
        data.update(members_data(rows))
        self.login(self.admin)
        return self.client.post(reverse("people:family_create"), data, **HX)

    def test_members_become_congregants_with_family_details(self):
        resp = self.post_family([
            {"first_name": "Tapiwa", "gender": "M", "date_of_birth": "1980-02-03", "phone": "+263771112222", "relationship": "head"},
            {"first_name": "Ruva", "last_name": "Chikwanha", "gender": "F", "relationship": "spouse"},
        ])
        self.assertEqual(resp.status_code, 204)
        family = Family.objects.get(name="Mutasa")
        tapiwa = family.members.get(first_name="Tapiwa")
        self.assertEqual((tapiwa.last_name, tapiwa.phone, tapiwa.outstation, tapiwa.parish), ("Mutasa", "+263771112222", self.bvi, self.parish))
        self.assertEqual(tapiwa.date_of_birth, date(1980, 2, 3))
        self.assertEqual(family.members.get(first_name="Ruva").last_name, "Chikwanha")
        self.assertEqual(family.head, tapiwa)

    def test_blank_member_card_is_ignored(self):
        resp = self.post_family([{"first_name": "Solo", "relationship": "head"}, {"relationship": "spouse"}])
        self.assertEqual(resp.status_code, 204)
        self.assertEqual(Family.objects.get(name="Mutasa").members.count(), 1)

    def test_family_without_members_is_allowed(self):
        self.assertEqual(self.post_family([{"relationship": "head"}]).status_code, 204)
        self.assertEqual(Family.objects.get(name="Mutasa").members.count(), 0)

    def test_two_heads_rejected_and_nothing_saved(self):
        resp = self.post_family([{"first_name": "A", "relationship": "head"}, {"first_name": "B", "relationship": "head"}])
        self.assertContains(resp, "only have one head")
        self.assertFalse(Family.objects.filter(name="Mutasa").exists())

    def test_member_birth_date_cannot_be_future(self):
        resp = self.post_family([{"first_name": "A", "date_of_birth": (date.today() + timedelta(days=5)).isoformat()}])
        self.assertContains(resp, "cannot be in the future")
        self.assertFalse(Family.objects.filter(name="Mutasa").exists())

    def test_new_section_is_created_with_the_family(self):
        resp = self.post_family([{"first_name": "A", "relationship": "head"}], new_section_name="St Joseph Youth")
        self.assertEqual(resp.status_code, 204)
        section = Section.objects.get(name="St Joseph Youth")
        self.assertEqual((section.parish, section.outstation), (self.parish, self.bvi))
        family = Family.objects.get(name="Mutasa")
        self.assertEqual(family.section, section)
        self.assertEqual(family.members.get().section, section)

    def test_typing_an_existing_section_reuses_it(self):
        self.post_family([{"first_name": "A"}], new_section_name="st ANNE")
        self.assertEqual(Section.objects.filter(name__iexact="St Anne").count(), 1)
        self.assertEqual(Family.objects.get(name="Mutasa").section, self.section)

    def test_invalid_family_does_not_leave_a_new_section_behind(self):
        resp = self.post_family([{"first_name": "A", "relationship": "head"}, {"first_name": "B", "relationship": "head"}], new_section_name="Ghost")
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(Section.objects.filter(name="Ghost").exists())

    def test_user_without_section_permission_cannot_add_sections(self):
        role = Role.objects.create(name="Clerk", permissions=["congregants.view", "congregants.create"])
        clerk = User.objects.create_user("clerk@t.test", "pw-Strong-123", first_name="C", last_name="K", parish=self.parish, role=role)
        self.client.force_login(clerk)
        url = reverse("people:congregant_create")
        self.assertNotIn("data-add-toggle", self.client.get(url, **HX).content.decode())
        resp = self.client.post(url, {"first_name": "Z", "last_name": "Y", "status": "active", "new_section_name": "Sneaky"}, **HX)
        self.assertEqual(resp.status_code, 204)
        self.assertFalse(Section.objects.filter(name="Sneaky").exists())
        self.client.force_login(self.admin)
        self.assertIn("data-add-toggle", self.client.get(url, **HX).content.decode())

    def test_edit_family_updates_members_and_removal_keeps_person(self):
        self.login(self.admin)
        extra = self.person("Patience", "Chari", self.bvi, family=self.family, relationship="spouse")
        data = {"name": "Chari", "outstation": self.luke.pk, "section": "", "address": "", "phone": ""}
        rows = [
            {"id": self.edmore.pk, "first_name": "Edmore", "last_name": "Chari", "relationship": "head", "phone": "0771"},
            {"id": extra.pk, "first_name": "Patience", "last_name": "Chari", "relationship": "spouse", "DELETE": "on"},
        ]
        data.update(members_data(rows, initial=2))
        self.assertEqual(self.client.post(reverse("people:family_edit", args=[self.family.pk]), data, **HX).status_code, 204)
        self.edmore.refresh_from_db(); extra.refresh_from_db()
        self.assertEqual((self.edmore.phone, self.edmore.outstation), ("0771", self.luke))
        self.assertIsNone(extra.family)
        self.assertTrue(Congregant.objects.filter(pk=extra.pk).exists())

    def test_edit_form_lists_existing_members(self):
        self.login(self.admin)
        html = self.client.get(reverse("people:family_edit", args=[self.family.pk]), **HX).content.decode()
        self.assertIn("Edmore", html)
        self.assertIn('name="members-0-first_name"', html)

    def test_activity_logged_for_members_and_section(self):
        from accounts.models import ActivityLog
        self.post_family([{"first_name": "Tapiwa", "relationship": "head"}], new_section_name="Youth")
        self.assertTrue(ActivityLog.objects.filter(target_type="Congregant", target_label="Tapiwa Mutasa").exists())
        self.assertTrue(ActivityLog.objects.filter(target_type="Section", target_label="Youth").exists())

    def test_member_cannot_be_added_to_other_parishes(self):
        self.post_family([{"first_name": "Tapiwa"}])
        self.assertEqual(Congregant.objects.filter(first_name="Tapiwa").get().parish, self.parish)


class AccountMenuTests(Base):
    def test_menu_has_profile_password_theme_and_signout(self):
        self.login(self.admin)
        html = self.client.get(reverse("core:dashboard")).content.decode()
        for needle in ("data-user-toggle", reverse("accounts:profile"), reverse("accounts:password_change"), "data-theme-toggle", "Sign out"):
            self.assertIn(needle, html)

    def test_online_label_is_gone_from_sidebar(self):
        self.login(self.admin)
        html = self.client.get(reverse("core:dashboard")).content.decode()
        self.assertNotIn('class="side-foot"', html)
        self.assertNotIn(">Online<", html)


class MainChurchTests(Base):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.grace = cls.person("Grace", "Moyo", None, gender="F")

    def names(self, user, **params):
        self.login(user)
        html = self.client.get(reverse("people:congregant_list"), params, **HX).content.decode()
        return [n for n in ("Edmore", "Nomsa", "Grace") if n in html]

    def test_filter_main_church(self):
        self.assertEqual(self.names(self.admin, station="main"), ["Grace"])

    def test_outstation_leader_does_not_see_main_church_by_default(self):
        self.assertEqual(self.names(self.leader), ["Edmore"])

    def test_leader_with_main_church_access_sees_both(self):
        self.leader.main_church_access = True
        self.leader.save()
        self.assertEqual(self.names(self.leader), ["Edmore", "Grace"])

    def test_main_church_only_user(self):
        self.leader.outstations.clear()
        self.leader.main_church_access = True
        self.leader.save()
        self.assertEqual(self.names(self.leader), ["Grace"])

    def test_location_choices_follow_access(self):
        self.login(self.leader)
        html = self.client.get(reverse("people:congregant_create"), **HX).content.decode()
        self.assertNotIn("Main church", html)
        self.leader.main_church_access = True
        self.leader.save()
        html = self.client.get(reverse("people:congregant_create"), **HX).content.decode()
        self.assertIn("Main church", html)

    def test_parish_page_lists_main_church(self):
        self.login(self.admin)
        html = self.client.get(reverse("core:parish")).content.decode()
        self.assertIn("Main church", html)
        self.assertIn("Parish church", html)
