import json

from django.core import mail
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse

from core.models import Outstation, Parish

from .models import ActivityLog, Role, User

HX = {"HTTP_HX_REQUEST": "true"}


def make_user(email, role_name, parish, **extra):
    extra.setdefault("first_name", email.split("@")[0].title())
    extra.setdefault("last_name", "Test")
    return User.objects.create_user(email, "Pass12345!x", parish=parish, role=Role.objects.get(name=role_name), **extra)


class Base(TestCase):
    def setUp(self):
        cache.clear()
        self.parish = Parish.objects.create(name="St Paul's Parish")
        self.other_parish = Parish.objects.create(name="Other Parish")
        self.bvirindi = Outstation.objects.create(parish=self.parish, name="Bvirindi")
        self.luke = Outstation.objects.create(parish=self.parish, name="St Luke")
        self.foreign = Outstation.objects.create(parish=self.other_parish, name="Elsewhere")
        self.admin = make_user("admin@x.org", "Parish Admin", self.parish, user_type="clergy", clergy_title="parish_priest")
        # These tests need a limited user who can see Users; the default Secretary cannot.
        office = Role.objects.get(name="Secretary", parish=None)
        office.permissions = sorted(office.codes | {"users.view"})
        office.save()
        self.secretary = make_user("sec@x.org", "Secretary", self.parish, position="Secretary")
        self.outsider = make_user("out@x.org", "Parish Admin", self.other_parish)

    def login(self, user, password="Pass12345!x"):
        self.assertTrue(self.client.login(username=user.email, password=password))

    def payload(self, **extra):
        data = {
            "first_name": "Joseph",
            "last_name": "Ndlovu",
            "email": "Joseph@X.org",
            "phone": "+263771000000",
            "role": Role.objects.get(name="Secretary").pk,
            "is_active": "on",
        }
        data.update(extra)
        return data

    def events(self, response):
        return json.loads(response.headers.get("HX-Trigger", "{}"))


class AuthFlowTests(Base):
    def test_login_is_case_insensitive_and_redirects(self):
        response = self.client.post(reverse("accounts:login"), {"username": "ADMIN@x.org", "password": "Pass12345!x"})
        self.assertRedirects(response, reverse("core:dashboard"))

    def test_bad_login_shows_error(self):
        response = self.client.post(reverse("accounts:login"), {"username": "admin@x.org", "password": "nope"})
        self.assertContains(response, "Email or password is incorrect.")

    def test_inactive_user_cannot_sign_in(self):
        self.secretary.is_active = False
        self.secretary.save()
        response = self.client.post(reverse("accounts:login"), {"username": "sec@x.org", "password": "Pass12345!x"})
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_anonymous_redirected_to_login(self):
        response = self.client.get(reverse("accounts:user_list"))
        self.assertEqual(response.status_code, 302)
        self.assertIn("/login/", response.url)

    def test_logout_requires_post(self):
        self.login(self.admin)
        self.assertEqual(self.client.get(reverse("accounts:logout")).status_code, 405)
        self.client.post(reverse("accounts:logout"))
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_forced_password_change_blocks_other_pages(self):
        self.secretary.must_change_password = True
        self.secretary.save()
        self.login(self.secretary)
        self.assertRedirects(self.client.get(reverse("core:dashboard")), reverse("accounts:password_change"))
        response = self.client.get(reverse("accounts:user_list"), **HX)
        self.assertEqual(response.headers["HX-Redirect"], reverse("accounts:password_change"))

    def test_password_change_clears_flag(self):
        self.secretary.must_change_password = True
        self.secretary.save()
        self.login(self.secretary)
        response = self.client.post(
            reverse("accounts:password_change"),
            {"old_password": "Pass12345!x", "new_password1": "Brand-new-Pw-81", "new_password2": "Brand-new-Pw-81"},
        )
        self.assertRedirects(response, reverse("core:dashboard"), fetch_redirect_response=False)
        self.secretary.refresh_from_db()
        self.assertFalse(self.secretary.must_change_password)
        self.assertEqual(self.client.get(reverse("core:dashboard")).status_code, 200)

    def test_email_password_reset_flow(self):
        self.client.post(reverse("accounts:password_forgot"), {"email": "SEC@x.org"})
        self.assertEqual(len(mail.outbox), 1)
        body = mail.outbox[0].body
        link = [line for line in body.splitlines() if "/password/reset/" in line][0].strip()
        path = link.split("://", 1)[1].split("/", 1)[1]
        page = self.client.get("/" + path, follow=True)
        self.assertEqual(page.status_code, 200)
        post_url = page.redirect_chain[-1][0] if page.redirect_chain else "/" + path
        response = self.client.post(post_url, {"new_password1": "Another-Pw-5521", "new_password2": "Another-Pw-5521"})
        self.assertRedirects(response, reverse("accounts:password_reset_complete"), fetch_redirect_response=False)
        self.assertTrue(self.client.login(username="sec@x.org", password="Another-Pw-5521"))

    def test_reset_link_survives_sign_in(self):
        self.client.post(reverse("accounts:password_forgot"), {"email": "sec@x.org"})
        link = [ln for ln in mail.outbox[0].body.splitlines() if "/password/reset/" in ln][0].strip()
        path = "/" + link.split("://", 1)[1].split("/", 1)[1]
        self.login(self.secretary)
        self.client.post(reverse("accounts:logout"))
        page = self.client.get(path, follow=True)
        self.assertContains(page, "Save password")

    def test_admin_emailed_link_is_valid(self):
        self.login(self.admin)
        self.client.post(reverse("accounts:user_reset_password", args=[self.secretary.pk]), {"method": "email"}, **HX)
        link = [ln for ln in mail.outbox[0].body.splitlines() if "/password/reset/" in ln][0].strip()
        path = "/" + link.split("://", 1)[1].split("/", 1)[1]
        self.client.post(reverse("accounts:logout"))
        self.assertContains(self.client.get(path, follow=True), "Save password")

    def test_reset_for_unknown_email_does_not_reveal(self):
        response = self.client.post(reverse("accounts:password_forgot"), {"email": "ghost@x.org"})
        self.assertRedirects(response, reverse("accounts:password_reset_sent"))
        self.assertEqual(len(mail.outbox), 0)


class LoginPageTests(Base):
    def attempt(self, password):
        return self.client.post(reverse("accounts:login"), {"username": "sec@x.org", "password": password})

    def test_lockout_after_repeated_failures(self):
        for _ in range(5):
            self.assertContains(self.attempt("wrong"), "Email or password is incorrect.")
        response = self.attempt("Pass12345!x")
        self.assertContains(response, "Too many attempts")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_lockout_is_per_email(self):
        for _ in range(5):
            self.attempt("wrong")
        response = self.client.post(reverse("accounts:login"), {"username": "admin@x.org", "password": "Pass12345!x"})
        self.assertEqual(response.status_code, 302)

    def test_success_resets_failure_count(self):
        for _ in range(4):
            self.attempt("wrong")
        self.assertEqual(self.attempt("Pass12345!x").status_code, 302)
        self.client.post(reverse("accounts:logout"))
        for _ in range(4):
            self.attempt("wrong")
        self.assertEqual(self.attempt("Pass12345!x").status_code, 302)

    def test_session_ends_with_browser_unless_remembered(self):
        self.client.post(reverse("accounts:login"), {"username": "sec@x.org", "password": "Pass12345!x"})
        self.assertTrue(self.client.session.get_expire_at_browser_close())
        self.client.post(reverse("accounts:logout"))
        self.client.post(reverse("accounts:login"), {"username": "sec@x.org", "password": "Pass12345!x", "remember_me": "on"})
        self.assertFalse(self.client.session.get_expire_at_browser_close())

    def test_login_shows_parish_name_when_single(self):
        Parish.objects.filter(pk=self.other_parish.pk).update(is_active=False)
        response = self.client.get(reverse("accounts:login"))
        self.assertContains(response, "St Paul&#x27;s Parish")
        self.assertContains(response, "Forgot password?")

    def test_password_screens_render_rules(self):
        self.login(self.secretary)
        response = self.client.get(reverse("accounts:password_change"))
        self.assertContains(response, "data-password-rules")
        self.assertContains(response, "Both passwords match")


class UserCrudTests(Base):
    def test_list_scoped_to_parish(self):
        self.login(self.admin)
        response = self.client.get(reverse("accounts:user_list"))
        self.assertContains(response, "sec@x.org")
        self.assertNotContains(response, "out@x.org")

    def test_search_and_clergy_filter_partial(self):
        self.login(self.admin)
        response = self.client.get(reverse("accounts:user_list"), {"kind": "clergy"}, HTTP_HX_REQUEST="true", HTTP_HX_TARGET="user-list")
        self.assertTemplateUsed(response, "users/_list.html")
        self.assertNotContains(response, "<html")
        self.assertContains(response, "admin@x.org")
        self.assertNotContains(response, "sec@x.org")
        response = self.client.get(reverse("accounts:user_list"), {"q": "sec"}, HTTP_HX_REQUEST="true", HTTP_HX_TARGET="user-list")
        self.assertContains(response, "sec@x.org")
        self.assertNotContains(response, "admin@x.org")

    def test_bad_uuid_filters_are_ignored(self):
        self.login(self.admin)
        self.assertEqual(self.client.get(reverse("accounts:user_list"), {"role": "zzz", "station": "nope"}).status_code, 200)

    def test_create_user_generates_temp_password(self):
        self.login(self.admin)
        response = self.client.post(
            reverse("accounts:user_create"),
            self.payload(outstations=[self.bvirindi.pk]),
            **HX,
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'class="cred"')
        user = User.objects.get(email="joseph@x.org")
        self.assertTrue(user.must_change_password)
        self.assertEqual(user.parish, self.parish)
        self.assertEqual(list(user.outstations.all()), [self.bvirindi])
        self.assertIn("refreshUsers", self.events(response))
        self.assertTrue(ActivityLog.objects.filter(action="created", target_label="Joseph Ndlovu").exists())

    def test_clergy_requires_title_and_clears_position(self):
        self.login(self.admin)
        response = self.client.post(reverse("accounts:user_create"), self.payload(user_type="clergy", position="Secretary"), **HX)
        self.assertContains(response, "Select a clergy title.")
        self.assertFalse(User.objects.filter(email="joseph@x.org").exists())
        self.client.post(reverse("accounts:user_create"), self.payload(user_type="clergy", clergy_title="deacon", position="Secretary"), **HX)
        user = User.objects.get(email="joseph@x.org")
        self.assertTrue(user.is_clergy)
        self.assertEqual(user.clergy_title, "deacon")
        self.assertEqual(user.position, "")

    def test_non_clergy_clears_title(self):
        self.login(self.admin)
        self.client.post(reverse("accounts:user_create"), self.payload(clergy_title="deacon", position="Catechist"), **HX)
        user = User.objects.get(email="joseph@x.org")
        self.assertFalse(user.is_clergy)
        self.assertEqual(user.clergy_title, "")
        self.assertEqual(user.standing, "Catechist")

    def test_create_user_with_new_role_copies_permissions(self):
        self.login(self.admin)
        base = Role.objects.get(name="Read only")
        response = self.client.post(
            reverse("accounts:user_create"),
            self.payload(role="", new_role_name="Catechist", new_role_from=base.pk, position="Catechist"),
            **HX,
        )
        self.assertEqual(response.status_code, 200)
        role = Role.objects.get(name="Catechist")
        self.assertEqual(role.codes, base.codes)
        self.assertFalse(role.is_system)
        user = User.objects.get(email="joseph@x.org")
        self.assertEqual(user.role, role)
        self.assertTrue(ActivityLog.objects.filter(action="created", target_type="Role", target_label="Catechist").exists())

    def test_new_role_with_no_template_has_no_permissions(self):
        self.login(self.admin)
        self.client.post(reverse("accounts:user_create"), self.payload(role="", new_role_name="Visitor", new_role_from=""), **HX)
        self.assertEqual(Role.objects.get(name="Visitor").codes, set())

    def test_new_role_name_must_be_unique(self):
        self.login(self.admin)
        response = self.client.post(reverse("accounts:user_create"), self.payload(role="", new_role_name="secretary"), **HX)
        self.assertContains(response, "A role with this name already exists.")
        self.assertFalse(User.objects.filter(email="joseph@x.org").exists())

    def test_role_or_new_role_required(self):
        self.login(self.admin)
        response = self.client.post(reverse("accounts:user_create"), self.payload(role=""), **HX)
        self.assertContains(response, "Select a role or create a new one.")

    def test_new_role_option_hidden_without_permission(self):
        priest = make_user("priest@x.org", "Parish Priest", self.parish, user_type="clergy", clergy_title="priest")
        self.login(priest)
        response = self.client.get(reverse("accounts:user_create"), **HX)
        self.assertNotContains(response, "data-new-role")
        response = self.client.post(
            reverse("accounts:user_create"),
            self.payload(role="", new_role_name="Sneaky"),
            **HX,
        )
        self.assertFalse(Role.objects.filter(name="Sneaky").exists())

    def test_position_suggestions_include_existing_and_defaults(self):
        self.login(self.admin)
        response = self.client.get(reverse("accounts:user_create"), **HX)
        self.assertContains(response, '<option value="Secretary">')
        self.assertContains(response, '<option value="Treasurer">')

    def test_custom_position_is_saved(self):
        self.login(self.admin)
        self.client.post(reverse("accounts:user_create"), self.payload(position="Altar server coordinator"), **HX)
        self.assertEqual(User.objects.get(email="joseph@x.org").position, "Altar server coordinator")

    def test_parish_council_type_keeps_position(self):
        self.login(self.admin)
        self.client.post(reverse("accounts:user_create"), self.payload(email="council@x.org", user_type="parish_council", position="Chairperson", clergy_title="deacon"), **HX)
        user = User.objects.get(email="council@x.org")
        self.assertEqual(user.user_type, "parish_council")
        self.assertFalse(user.is_clergy)
        self.assertEqual(user.clergy_title, "")
        self.assertEqual(user.position, "Chairperson")
        self.assertEqual(user.standing, "Chairperson")

    def test_clergy_radio_values_work(self):
        self.login(self.admin)
        self.client.post(reverse("accounts:user_create"), self.payload(user_type="clergy", clergy_title="priest"), **HX)
        self.assertTrue(User.objects.get(email="joseph@x.org").is_clergy)
        self.client.post(reverse("accounts:user_create"), self.payload(email="b@x.org", user_type="staff", position="Treasurer"), **HX)
        self.assertFalse(User.objects.get(email="b@x.org").is_clergy)

    def test_duplicate_email_rejected_case_insensitively(self):
        self.login(self.admin)
        response = self.client.post(reverse("accounts:user_create"), self.payload(email="SEC@X.ORG"), **HX)
        self.assertContains(response, "already exists")

    def test_cannot_assign_outstation_of_other_parish(self):
        self.login(self.admin)
        response = self.client.post(reverse("accounts:user_create"), self.payload(outstations=[self.foreign.pk]), **HX)
        self.assertFalse(User.objects.filter(email="joseph@x.org").exists())
        self.assertEqual(response.status_code, 200)

    def test_edit_user(self):
        self.login(self.admin)
        response = self.client.post(
            reverse("accounts:user_edit", args=[self.secretary.pk]),
            self.payload(email="sec@x.org", first_name="Grace"),
            **HX,
        )
        self.assertEqual(response.status_code, 204)
        self.secretary.refresh_from_db()
        self.assertEqual(self.secretary.first_name, "Grace")

    def test_cannot_touch_other_parish_user(self):
        self.login(self.admin)
        self.assertEqual(self.client.get(reverse("accounts:user_detail", args=[self.outsider.pk])).status_code, 404)

    def test_toggle_active(self):
        self.login(self.admin)
        self.client.post(reverse("accounts:user_toggle_active", args=[self.secretary.pk]), **HX)
        self.secretary.refresh_from_db()
        self.assertFalse(self.secretary.is_active)
        self.client.post(reverse("accounts:user_toggle_active", args=[self.secretary.pk]), **HX)
        self.secretary.refresh_from_db()
        self.assertTrue(self.secretary.is_active)

    def test_cannot_deactivate_or_delete_self(self):
        self.login(self.admin)
        extra = make_user("second@x.org", "Parish Admin", self.parish)
        self.client.post(reverse("accounts:user_toggle_active", args=[self.admin.pk]), **HX)
        self.client.post(reverse("accounts:user_delete", args=[self.admin.pk]), **HX)
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.is_active)
        self.assertTrue(User.objects.filter(pk=self.admin.pk).exists())
        self.assertTrue(extra.is_active)

    def test_last_admin_cannot_be_deactivated_or_deleted(self):
        root = User.objects.create_superuser("root@x.org", "Pass12345!x", first_name="Root", last_name="User", parish=self.parish)
        self.login(root)
        self.client.post(reverse("accounts:user_toggle_active", args=[self.admin.pk]), **HX)
        self.client.post(reverse("accounts:user_delete", args=[self.admin.pk]), **HX)
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.is_active)
        self.assertTrue(User.objects.filter(pk=self.admin.pk).exists())

    def test_second_admin_can_be_deactivated(self):
        second = make_user("second@x.org", "Parish Admin", self.parish)
        self.login(self.admin)
        self.client.post(reverse("accounts:user_toggle_active", args=[second.pk]), **HX)
        second.refresh_from_db()
        self.assertFalse(second.is_active)

    def test_demoting_last_admin_blocked(self):
        root = User.objects.create_superuser("root@x.org", "Pass12345!x", first_name="Root", last_name="User", parish=self.parish)
        self.login(root)
        response = self.client.post(
            reverse("accounts:user_edit", args=[self.admin.pk]),
            self.payload(email="admin@x.org", role=Role.objects.get(name="Secretary").pk),
            **HX,
        )
        self.assertContains(response, "only active Parish Admin")
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.role.name, "Parish Admin")

    def test_own_role_and_status_cannot_be_changed(self):
        self.login(self.secretary)
        Role.objects.filter(name="Secretary").update(permissions=sorted(Role.objects.get(name="Secretary").codes | {"users.edit"}))
        secretary = User.objects.get(pk=self.secretary.pk)
        self.login(secretary)
        response = self.client.post(
            reverse("accounts:user_edit", args=[secretary.pk]),
            self.payload(email="sec@x.org", role=Role.objects.get(name="Parish Admin").pk),
            **HX,
        )
        secretary.refresh_from_db()
        self.assertEqual(secretary.role.name, "Secretary")
        self.assertTrue(secretary.is_active)

    def test_delete_user(self):
        self.login(self.admin)
        response = self.client.post(reverse("accounts:user_delete", args=[self.secretary.pk]), **HX)
        self.assertEqual(response.status_code, 204)
        self.assertFalse(User.objects.filter(pk=self.secretary.pk).exists())

    def test_admin_temp_password_reset(self):
        self.login(self.admin)
        response = self.client.post(reverse("accounts:user_reset_password", args=[self.secretary.pk]), {"method": "temp"}, **HX)
        self.assertEqual(response.status_code, 200)
        self.secretary.refresh_from_db()
        self.assertTrue(self.secretary.must_change_password)
        self.assertFalse(self.secretary.check_password("Pass12345!x"))

    def test_admin_email_reset(self):
        self.login(self.admin)
        response = self.client.post(reverse("accounts:user_reset_password", args=[self.secretary.pk]), {"method": "email"}, **HX)
        self.assertEqual(response.status_code, 204)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["sec@x.org"])


class PermissionTests(Base):
    def test_secretary_can_view_but_not_create_users(self):
        self.login(self.secretary)
        self.assertEqual(self.client.get(reverse("accounts:user_list")).status_code, 200)
        response = self.client.post(reverse("accounts:user_create"), self.payload(), **HX)
        self.assertEqual(response.status_code, 204)
        self.assertIn("permission", self.events(response)["toast"]["message"])
        self.assertFalse(User.objects.filter(email="joseph@x.org").exists())

    def test_forbidden_page_renders_403(self):
        self.login(self.secretary)
        self.assertEqual(self.client.get(reverse("accounts:role_list")).status_code, 403)

    def test_nav_hides_pages_without_permission(self):
        self.login(self.secretary)
        html = self.client.get(reverse("core:dashboard")).content.decode()
        self.assertIn("Users", html)
        self.assertNotIn(reverse("accounts:role_list"), html)

    def test_cannot_assign_role_above_own(self):
        treasurer = make_user("tre@x.org", "Parish Treasurer", self.parish)
        role = Role.objects.get(name="Parish Priest")
        self.assertFalse(treasurer.can_assign(role))
        self.assertTrue(self.admin.can_assign(role))

    def test_priest_cannot_manage_admin(self):
        priest = make_user("priest@x.org", "Parish Priest", self.parish, user_type="clergy", clergy_title="priest")
        self.assertFalse(priest.can_manage(self.admin))
        self.assertTrue(self.admin.can_manage(priest))

    def test_priest_cannot_delete_users(self):
        priest = make_user("priest@x.org", "Parish Priest", self.parish, user_type="clergy", clergy_title="priest")
        self.login(priest)
        response = self.client.post(reverse("accounts:user_delete", args=[self.secretary.pk]), **HX)
        self.assertEqual(response.status_code, 204)
        self.assertTrue(User.objects.filter(pk=self.secretary.pk).exists())

    def test_role_dropdown_limited_to_assignable(self):
        priest = make_user("priest@x.org", "Parish Priest", self.parish, user_type="clergy", clergy_title="priest")
        self.login(priest)
        response = self.client.get(reverse("accounts:user_create"), **HX)
        self.assertNotContains(response, ">Parish Admin<")
        self.assertContains(response, ">Secretary<")


class RoleTests(Base):
    def test_create_edit_delete_role(self):
        self.login(self.admin)
        response = self.client.post(
            reverse("accounts:role_create"),
            {"name": "Catechist", "description": "Teaches", "perm": ["congregants.view", "families.view"]},
            **HX,
        )
        self.assertEqual(response.status_code, 204)
        role = Role.objects.get(name="Catechist")
        self.assertEqual(sorted(role.permissions), ["congregants.view", "families.view"])
        self.client.post(reverse("accounts:role_edit", args=[role.pk]), {"name": "Catechist", "perm": ["congregants.view"]}, **HX)
        role.refresh_from_db()
        self.assertEqual(role.permissions, ["congregants.view"])
        response = self.client.post(reverse("accounts:role_delete", args=[role.pk]), **HX)
        self.assertFalse(Role.objects.filter(pk=role.pk).exists())

    def test_cannot_delete_system_or_in_use_role(self):
        self.login(self.admin)
        sec = Role.objects.get(name="Secretary")
        self.client.post(reverse("accounts:role_delete", args=[sec.pk]), **HX)
        self.assertTrue(Role.objects.filter(pk=sec.pk).exists())
        custom = Role.objects.create(name="Custom", permissions=["users.view"])
        make_user("cust@x.org", "Secretary", self.parish).__class__.objects.filter(email="cust@x.org").update(role=custom)
        self.client.post(reverse("accounts:role_delete", args=[custom.pk]), **HX)
        self.assertTrue(Role.objects.filter(pk=custom.pk).exists())

    def test_admin_role_is_locked(self):
        self.login(self.admin)
        role = Role.objects.get(name="Parish Admin")
        self.client.post(reverse("accounts:role_edit", args=[role.pk]), {"name": "Renamed", "perm": []}, **HX)
        role.refresh_from_db()
        self.assertEqual(role.name, "Parish Admin")
        self.assertTrue(role.grants_all)
        self.assertGreater(len(role.codes), 20)

    def test_cannot_grant_permissions_you_lack(self):
        priest = make_user("priest@x.org", "Parish Priest", self.parish, user_type="clergy", clergy_title="priest")
        Role.objects.filter(name="Parish Priest").update(permissions=sorted(Role.objects.get(name="Parish Priest").codes | {"roles.create", "roles.edit"}))
        priest = User.objects.get(pk=priest.pk)
        self.login(priest)
        response = self.client.post(reverse("accounts:role_create"), {"name": "Sneaky", "perm": ["users.delete"]}, **HX)
        self.assertContains(response, "only grant permissions you hold")
        self.assertFalse(Role.objects.filter(name="Sneaky").exists())

    def test_default_roles_seeded(self):
        names = set(Role.objects.values_list("name", flat=True))
        self.assertTrue({"Parish Admin", "Parish Priest", "Secretary", "Parish Treasurer", "Outstation Leader", "Read only"} <= names)


class ParishTests(Base):
    def test_outstation_crud(self):
        self.login(self.admin)
        response = self.client.post(reverse("core:outstation_create"), {"name": "St Joseph", "code": "SJ", "is_active": "on"}, **HX)
        self.assertEqual(response.status_code, 204)
        station = Outstation.objects.get(name="St Joseph")
        self.assertEqual(station.parish, self.parish)
        dup = self.client.post(reverse("core:outstation_create"), {"name": "st joseph", "is_active": "on"}, **HX)
        self.assertContains(dup, "already has an outstation")
        self.client.post(reverse("core:outstation_edit", args=[station.pk]), {"name": "St Joseph Mission", "is_active": "on"}, **HX)
        station.refresh_from_db()
        self.assertEqual(station.name, "St Joseph Mission")
        self.client.post(reverse("core:outstation_delete", args=[station.pk]), **HX)
        self.assertFalse(Outstation.objects.filter(pk=station.pk).exists())

    def test_cannot_delete_outstation_with_users(self):
        self.login(self.admin)
        self.secretary.outstations.add(self.bvirindi)
        self.client.post(reverse("core:outstation_delete", args=[self.bvirindi.pk]), **HX)
        self.assertTrue(Outstation.objects.filter(pk=self.bvirindi.pk).exists())

    def test_cannot_edit_other_parish_outstation(self):
        self.login(self.admin)
        self.assertEqual(self.client.get(reverse("core:outstation_edit", args=[self.foreign.pk])).status_code, 404)

    def test_pages_render(self):
        self.login(self.admin)
        for name in ["core:dashboard", "core:parish", "accounts:role_list", "accounts:log_list", "accounts:profile", "accounts:user_list"]:
            self.assertEqual(self.client.get(reverse(name)).status_code, 200, name)

    def test_modal_partials_render(self):
        self.login(self.admin)
        urls = [
            reverse("accounts:user_create"),
            reverse("accounts:user_edit", args=[self.secretary.pk]),
            reverse("accounts:user_detail", args=[self.secretary.pk]),
            reverse("accounts:user_reset_password", args=[self.secretary.pk]),
            reverse("accounts:user_delete", args=[self.secretary.pk]),
            reverse("accounts:role_create"),
            reverse("accounts:role_edit", args=[Role.objects.create(name="Local Secretary", parish=self.parish).pk]),
            reverse("accounts:role_edit", args=[Role.objects.create(name="Local Parish Admin", parish=self.parish).pk]),
            reverse("accounts:role_delete", args=[Role.objects.create(name="Temp role", parish=self.parish).pk]),
            reverse("core:parish_edit"),
            reverse("core:outstation_create"),
            reverse("core:outstation_edit", args=[self.bvirindi.pk]),
            reverse("core:outstation_delete", args=[self.bvirindi.pk]),
        ]
        for url in urls:
            response = self.client.get(url, **HX)
            self.assertEqual(response.status_code, 200, url)
            self.assertContains(response, "modal-backdrop")

    def test_service_worker_and_manifest(self):
        response = self.client.get("/sw.js")
        self.assertEqual(response.status_code, 200)
        self.assertIn("javascript", response["Content-Type"])
        self.assertContains(response, "/offline/")
        self.assertEqual(self.client.get("/manifest.webmanifest").status_code, 200)
        self.assertEqual(self.client.get("/offline/").status_code, 200)


class RolesUnderUsersTests(Base):
    def test_roles_live_under_users_url(self):
        self.assertEqual(reverse("accounts:role_list"), "/users/roles/")
        self.assertTrue(reverse("accounts:role_create").startswith("/users/roles/"))

    def test_sidebar_has_users_but_no_roles_entry(self):
        self.login(self.admin)
        html = self.client.get(reverse("accounts:role_list")).content.decode()
        sidebar = html.split('<nav class="nav"')[1].split("</nav>")[0]
        self.assertIn(">Users<", sidebar)
        self.assertNotIn(">Roles<", sidebar)
        self.assertIn('class="active"', sidebar.split(">Users<")[0].rsplit("<a", 1)[1])

    def test_tabs_show_on_both_pages(self):
        self.login(self.admin)
        for name in ("accounts:user_list", "accounts:role_list"):
            html = self.client.get(reverse(name)).content.decode()
            self.assertIn('class="tabs"', html)
            self.assertIn(reverse("accounts:role_list"), html)

    def test_roles_tab_hidden_without_roles_view(self):
        self.login(self.secretary)
        html = self.client.get(reverse("accounts:user_list")).content.decode()
        tabs = html.split('<nav class="tabs"')[1].split("</nav>")[0]
        self.assertIn("Users", tabs)
        self.assertNotIn("Roles", tabs)
        self.assertEqual(self.client.get(reverse("accounts:role_list")).status_code, 403)

    def test_user_detail_uuid_route_still_resolves(self):
        self.login(self.admin)
        self.assertEqual(self.client.get(reverse("accounts:user_detail", args=[self.secretary.pk]), **HX).status_code, 200)


class LoginPageTests(Base):
    def test_login_page_has_no_placeholder_or_hint(self):
        response = self.client.get(reverse("accounts:login"))
        self.assertNotContains(response, "you@parish.org")
        self.assertNotContains(response, "First time here")

    def test_first_login_goes_straight_to_password_change(self):
        self.secretary.must_change_password = True
        self.secretary.save()
        response = self.client.post(reverse("accounts:login"), {"username": "sec@x.org", "password": "Pass12345!x"})
        self.assertRedirects(response, reverse("accounts:password_change"))


class EmailSettingsTests(Base):
    def setUp(self):
        super().setUp()
        User.objects.filter(pk=self.admin.pk).update(is_superuser=True)

    def form(self, **extra):
        data = {"host": "smtp.example.org", "port": 465, "security": "ssl", "username": "mailer", "password": "s3cret-pass", "from_name": "St Paul's", "from_email": "parish@example.org"}
        data.update(extra)
        return data

    def test_secretary_cannot_open_settings(self):
        self.login(self.secretary)
        self.assertEqual(self.client.get(reverse("core:settings")).status_code, 403)
        self.assertEqual(self.client.post(reverse("core:settings_email_edit"), self.form()).status_code, 403)

    def test_admin_saves_settings_with_encrypted_password(self):
        from core.models import EmailSettings

        self.login(self.admin)
        response = self.client.post(reverse("core:settings_email_edit"), self.form(), **HX)
        self.assertEqual(response.status_code, 204)
        self.assertIn("refreshSettings", self.events(response))
        conf = EmailSettings.load()
        self.assertEqual(conf.host, "smtp.example.org")
        self.assertNotIn("s3cret-pass", conf.password_encrypted)
        self.assertEqual(conf.password, "s3cret-pass")
        self.assertNotContains(self.client.get(reverse("core:settings_email_edit")), "s3cret-pass")

    def test_blank_password_keeps_saved_one(self):
        from core.models import EmailSettings

        self.login(self.admin)
        self.client.post(reverse("core:settings_email_edit"), self.form())
        self.client.post(reverse("core:settings_email_edit"), self.form(password="", port=587, security="tls"), **HX)
        conf = EmailSettings.load()
        self.assertEqual(conf.password, "s3cret-pass")
        self.assertEqual(conf.security, "tls")

    def test_sender_required_when_host_set(self):
        self.login(self.admin)
        response = self.client.post(reverse("core:settings_email_edit"), self.form(from_email=""), **HX)
        self.assertContains(response, "Enter the address emails are sent from.")

    def test_backend_uses_saved_settings(self):
        from django.core.mail import get_connection

        from core.models import EmailSettings

        conf = EmailSettings.load()
        conf.host, conf.port, conf.security, conf.from_email = "smtp.example.org", 465, "ssl", "parish@example.org"
        conf.username = "mailer"
        conf.set_password("pw")
        conf.save()
        backend = get_connection("core.mail.ConfiguredEmailBackend")
        self.assertEqual(backend.inner.host, "smtp.example.org")
        self.assertTrue(backend.inner.use_ssl)
        self.assertFalse(backend.inner.use_tls)
        self.assertEqual(backend.inner.password, "pw")
