from datetime import date

from django.core import mail
from django.test import TestCase, override_settings
from django.urls import URLResolver, get_resolver, reverse

from accounts.models import Role, User
from core.models import Deanery, Diocese, EmailSettings, Outstation, Parish
from finance.models import FinanceAccount, FinanceCategory, FinanceTransaction
from guilds.models import Guild, GuildMembership
from people.models import Congregant, Family, Section
from sacraments.models import Baptism, Confirmation, Marriage, FirstCommunion, Ordination
from communications.models import Announcement, Notification
from governance.models import LeadershipAppointment, LeadershipCommittee
from meetings.models import ActionItem, Meeting
from records.models import Document, DocumentVersion


def uuid_routes(patterns=None, namespace=""):
    for p in patterns or get_resolver().url_patterns:
        if isinstance(p, URLResolver):
            if p.namespace != "admin":
                yield from uuid_routes(p.url_patterns, p.namespace or namespace)
        elif "<uuid:" in str(p.pattern):
            yield namespace, p.name, list(p.pattern.converters)


class IsolationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        a, b = Parish.objects.create(name="A"), Parish.objects.create(name="B")
        role = Role.objects.get(name="Parish Admin")
        cls.a, cls.b = a, b
        cls.admin = User.objects.create_user("a@x.org", "Pass12345!x", parish=a, role=role, first_name="A", last_name="A")
        person = Congregant.objects.create(parish=b, first_name="Zed", last_name="Hidden")
        rite = dict(parish=b, congregant=person, date=date(2026, 1, 1), place="B", minister="B")
        account = FinanceAccount.objects.create(parish=b, name="B cash", opening_date=date(2026, 1, 1))
        category = FinanceCategory.objects.create(parish=b, name="B costs", kind="expense")
        guild = Guild.objects.create(parish=b, name="B guild")
        cls.person, cls.account, cls.category = person, account, category
        cls.objects = {
            "parish": b,
            "role": Role.objects.create(name="B role", parish=b),
            "user": User.objects.create_user("b@x.org", "Pass12345!x", parish=b, role=role, first_name="B", last_name="B"),
            "outstation": Outstation.objects.create(parish=b, name="B station"),
            "account": account,
            "category": category,
            "transaction": FinanceTransaction.objects.create(
                parish=b, account=account, category=category, kind="expense", amount=5, description="x", date=date(2026, 2, 1)
            ),
            "guild": guild,
            "membership": GuildMembership.objects.create(parish=b, guild=guild, congregant=person, joined_on=date(2026, 1, 1)),
            "congregant": person,
            "family": Family.objects.create(parish=b, name="B family"),
            "section": Section.objects.create(parish=b, name="B section"),
            "baptism": Baptism.objects.create(**rite),
            "confirmation": Confirmation.objects.create(**rite),
            "communion": FirstCommunion.objects.create(**rite),
            "ordination": Ordination.objects.create(**rite, order="deacon"),
            "marriage": Marriage.objects.create(
                parish=b, groom_name="G", bride_name="H", date=date(2026, 1, 1), place="B", minister="B"
            ),
        }
        meeting = Meeting.objects.create(title="B meet", scope_type="parish", parish=b, starts_at="2026-03-01T10:00Z")
        document = Document.objects.create(title="B doc", scope_type="parish", parish=b)
        committee = LeadershipCommittee.objects.create(scope_type="parish", parish=b, term_start=date(2026, 1, 1))
        announcement = Announcement.objects.create(title="B news", body="x", scope_type="parish", parish=b, created_by=cls.admin)
        cls.objects.update({
            "governance": committee,
            "appointment": LeadershipAppointment.objects.create(committee=committee, congregant=person, position="chairman", appointed_on=date(2026, 2, 1)),
            "meetings": meeting,
            "action": ActionItem.objects.create(meeting=meeting, title="x"),
            "records": document,
            "version": DocumentVersion.objects.bulk_create([DocumentVersion(document=document, version_number=1, file="private_records/x.pdf")])[0],
            "communications": announcement,
            "notification": Notification.objects.create(announcement=announcement, recipient=cls.objects["user"]),
        })
        cls.objects["deanery"] = Deanery.objects.create(name="B deanery", diocese=Diocese.objects.create(name="B diocese"))
        cls.objects["parishmember"] = cls.objects["user"].memberships.get()
        cls.objects["overseer"] = cls.objects["user"]

    def setUp(self):
        self.client.force_login(self.admin)

    def urls(self):
        for ns, name, args in uuid_routes():
            new_apps = {"governance", "meetings", "records", "communications"}
            if ns in new_apps:
                special = {"appointment_delete": "appointment", "action_status": "action", "version_download": "version", "read": "notification"}
                values = [self.objects[special.get(name, ns)].pk]
                if "str" in args or name in ("status", "action_status"):
                    values.append("completed")
                yield reverse(f"{ns}:{name}", args=values)
            elif "transaction_pk" in args:
                yield reverse(f"{ns}:{name}", args=[self.objects["guild"].pk, self.objects["transaction"].pk])
            elif "officer_pk" in args:
                yield reverse(f"{ns}:{name}", args=[self.objects["guild"].pk, self.objects["membership"].pk])
            elif "membership_pk" in args:
                yield reverse(f"{ns}:{name}", args=[self.objects["membership"].pk])
            elif "kind" in args:
                for kind in ("baptism", "communion", "confirmation", "marriage", "ordination"):
                    yield reverse(f"{ns}:{name}", args=[kind, self.objects[kind].pk])
            else:
                key = name.split("_")[0]
                if ns == "guilds":
                    key = "guild"
                yield reverse(f"{ns}:{name}", args=[self.objects[key].pk])

    def test_every_record_route_refuses_another_parish(self):
        before = {k: type(o).objects.filter(pk=o.pk).values().get() for k, o in self.objects.items()}
        for url in self.urls():
            for method in (self.client.get, self.client.post):
                with self.subTest(url=url, method=method.__name__):
                    response = method(url)
                    refused_early = response.status_code == 204 and '"error"' in response.headers.get("HX-Trigger", "")
                    self.assertTrue(refused_early or response.status_code in (403, 404, 405), response.status_code)
        for key, obj in self.objects.items():
            self.assertEqual(type(obj).objects.filter(pk=obj.pk).values().get(), before[key], key)

    def test_foreign_ids_in_forms_are_rejected(self):
        self.client.post(reverse("finance:transaction_create"), {
            "kind": "expense", "account": self.account.pk, "category": self.category.pk,
            "amount": "5", "description": "leak", "date": "2026-03-01", "status": "posted",
        })
        self.assertFalse(FinanceTransaction.objects.filter(description="leak").exists())
        found = self.client.get(reverse("people:congregant_lookup"), {"q": "Hidden"})
        self.assertEqual(found.json()["results"], [])

    def test_only_superusers_see_across_parishes(self):
        self.a.diocese = Diocese.objects.create(name="D")
        self.a.save()
        pages = [reverse("core:diocese"), reverse("core:parishes")]
        for url in pages:
            self.assertEqual(self.client.get(url).status_code, 403)
        self.assertEqual(self.client.post(reverse("core:parish_new"), {"name": "C"}).status_code, 403)
        self.client.force_login(User.objects.create_superuser("r@x.org", "Pass12345!x", first_name="R", last_name="R"))
        for url in pages:
            self.assertEqual(self.client.get(url).status_code, 200)

    def test_superuser_adds_parish_and_member(self):
        boss = User.objects.create_superuser("r@x.org", "Pass12345!x", first_name="R", last_name="R")
        response = self.client.post(reverse("accounts:login"), {"username": "r@x.org", "password": "Pass12345!x"})
        self.client.logout()
        response = self.client.post(reverse("accounts:login"), {"username": "r@x.org", "password": "Pass12345!x"})
        self.assertRedirects(response, reverse("core:start"))
        diocese = Diocese.objects.create(name="D")
        deanery = Deanery.objects.create(name="Central Deanery", diocese=diocese)
        self.client.post(reverse("core:parish_new"), {"name": "C", "deanery": deanery.pk})
        parish = Parish.objects.get(name="C")
        self.assertEqual(parish.diocese, diocese)
        self.assertEqual(parish.deanery, deanery)
        role = Role.objects.get(name="Secretary", parish=None)
        data = {"email": "n@x.org", "first_name": "N", "last_name": "M", "role": role.pk}
        self.assertContains(self.client.post(reverse("core:parish_member_add", args=[parish.pk]), data), "Account created")
        user = User.objects.get(email="n@x.org")
        self.assertEqual((user.parish, user.must_change_password), (parish, True))
        for url in ("core:start", "core:parishes", "core:deaneries", "core:overseers"):
            self.assertEqual(self.client.get(reverse(url)).status_code, 200)
        self.assertContains(self.client.get(reverse("core:parish_manage", args=[parish.pk])), "n@x.org")
        self.client.post(reverse("core:parishmember_remove", args=[user.memberships.get().pk]))
        self.assertFalse(user.memberships.exists())

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_reset_email_is_sent_in_the_parish_name(self):
        EmailSettings.objects.create(pk=1, host="smtp.x.org", from_email="no-reply@x.org")
        self.client.logout()
        self.client.post(reverse("accounts:password_forgot"), {"email": "a@x.org"})
        self.assertEqual(mail.outbox[0].from_email, "A <no-reply@x.org>")

    def test_overseer_reads_finances_of_own_diocese_only(self):
        diocese = Diocese.objects.create(name="D")
        self.a.diocese = diocese
        self.a.save()
        bishop = User.objects.create_user("o@x.org", "Pass12345!x", first_name="O", last_name="O")
        diocese.overseers.add(bishop)
        self.client.force_login(bishop)
        for name in ("core:diocese", "finance:dashboard", "finance:transactions", "finance:reports"):
            self.assertEqual(self.client.get(reverse(name)).status_code, 200, name)
        self.assertEqual(self.client.get(reverse("finance:transaction_create")).status_code, 403)
        self.client.post(reverse("accounts:switch_parish"), {"parish": self.b.pk})
        account = reverse("finance:account_edit", args=[self.account.pk])
        self.assertIn(self.client.get(account).status_code, (403, 404))
        self.assertNotContains(self.client.get(reverse("finance:transactions")), "B cash")

        self.client.post(reverse("accounts:profile"), {"first_name": "New", "last_name": "O", "phone": ""})
        bishop.refresh_from_db()
        self.assertEqual((bishop.first_name, bishop.parish), ("New", None))
        self.assertFalse(bishop.memberships.exists())

    def test_parish_admin_cannot_manage_an_overseer(self):
        other = User.objects.create_user(
            "o@x.org", "Pass12345!x", parish=self.a, role=Role.objects.get(name="Read only"), first_name="O", last_name="O"
        )
        Diocese.objects.create(name="D").overseers.add(other)
        self.assertFalse(self.admin.can_manage(other))

    def test_overseer_reads_records_but_changes_nothing(self):
        self.b.diocese = Diocese.objects.create(name="E")
        self.b.save()
        bishop = User.objects.create_user("e@x.org", "Pass12345!x", first_name="E", last_name="E")
        self.b.diocese.overseers.add(bishop)
        self.client.force_login(bishop)
        for key, name in (("congregant", "people:congregant_detail"), ("family", "people:family_detail"),
                          ("baptism", "sacraments:baptism_detail"), ("guild", "guilds:detail")):
            self.assertEqual(self.client.get(reverse(name, args=[self.objects[key].pk])).status_code, 200, name)
        before = {k: type(o).objects.filter(pk=o.pk).values().get() for k, o in self.objects.items()}
        for url in self.urls():
            self.client.post(url)
        for key, obj in self.objects.items():
            self.assertEqual(type(obj).objects.filter(pk=obj.pk).values().get(), before[key], key)
        certificate = reverse("sacraments:certificate", args=["baptism", self.objects["baptism"].pk])
        self.assertEqual(self.client.get(certificate).status_code, 403)


class DeaneryHierarchyTests(TestCase):
    def test_deanery_belongs_to_one_diocese_and_parish_inherits_diocese(self):
        first_diocese = Diocese.objects.create(name="Diocese One")
        second_diocese = Diocese.objects.create(name="Diocese Two")
        first = Deanery.objects.create(name="Central", diocese=first_diocese)
        second = Deanery.objects.create(name="Central", diocese=second_diocese)

        parish = Parish.objects.create(name="St Peter", deanery=first)
        self.assertEqual(parish.diocese_id, first_diocese.pk)
        self.assertEqual(first.parishes.get(), parish)
        self.assertNotEqual(first.pk, second.pk)

    def test_deanery_names_are_unique_inside_a_diocese(self):
        from django.db import IntegrityError, transaction

        diocese = Diocese.objects.create(name="Diocese One")
        Deanery.objects.create(name="Central", diocese=diocese)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Deanery.objects.create(name="Central", diocese=diocese)

    def test_parish_platform_form_requires_a_deanery(self):
        from core.forms import NewParishForm

        form = NewParishForm(data={"name": "St Peter"})
        self.assertFalse(form.is_valid())
        self.assertIn("deanery", form.errors)
