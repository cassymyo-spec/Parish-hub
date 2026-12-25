from django.db import transaction
import logging
import uuid

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import (
    LoginView,
    LogoutView,
    PasswordChangeView,
    PasswordResetConfirmView,
    PasswordResetView,
)
from django.core.cache import cache
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy

from core.models import Outstation, Parish

from .forms import (
    ChangePasswordForm,
    LoginForm,
    PasswordResetForm,
    ProfileForm,
    ResetConfirmForm,
    RoleForm,
    UserForm,
)
from .models import ActivityLog, Role, User, ParishMembership
from .permissions import MODULES, OPS, forbidden, is_htmx, module_ops, require, toast_header
from .tokens import reset_token_generator
from . import throttle
from .services import bind_all, current_parish, is_last_admin, member_ids, record, temp_password, visible_users

logger = logging.getLogger(__name__)

PAGE_SIZE = 15
LOG_PAGE_SIZE = 25


def parse_uuid(value):
    try:
        return uuid.UUID(str(value))
    except (ValueError, TypeError):
        return None


def done(message, kind="success", **events):
    events.setdefault("closeModal", {})
    return HttpResponse(status=204, headers={"HX-Trigger": toast_header(message, kind, **events)})


def fail(message):
    return HttpResponse(status=204, headers={"HX-Trigger": toast_header(message, "error")})


class SignInView(LoginView):
    template_name = "auth/login.html"
    authentication_form = LoginForm
    redirect_authenticated_user = True

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        parishes = list(Parish.objects.filter(is_active=True)[:2])
        ctx["parish_name"] = parishes[0].name if len(parishes) == 1 else ""
        return ctx

    def get_success_url(self):
        if self.request.user.must_change_password:
            return reverse("accounts:password_change")
        if self.request.user.is_superuser and not self.get_redirect_url():
            return reverse("core:start")
        return super().get_success_url()

    def form_valid(self, form):
        from access_control.context import activate_request_context
        activate_request_context(form.get_user(), self.request)
        response = super().form_valid(form)
        if not form.cleaned_data.get("remember_me"):
            self.request.session.set_expiry(0)
        return response


class SignOutView(LogoutView):
    pass


class ForgotPasswordView(PasswordResetView):
    template_name = "auth/forgot.html"
    form_class = PasswordResetForm
    email_template_name = "emails/password_reset_email.txt"
    subject_template_name = "emails/password_reset_subject.txt"
    success_url = reverse_lazy("accounts:password_reset_sent")
    token_generator = reset_token_generator
    RESET_LIMIT = 5
    RESET_WINDOW = 60 * 60

    def post(self, request, *args, **kwargs):
        """At most 5 reset requests per hour per address: stops email flooding."""
        key = f"pwreset:{throttle.client_ip(request)}"
        cache.add(key, 0, self.RESET_WINDOW)
        try:
            count = cache.incr(key)
        except ValueError:
            cache.set(key, 1, self.RESET_WINDOW)
            count = 1
        if count > self.RESET_LIMIT:
            form = self.get_form()
            form.is_valid()
            form.add_error("email", "Too many requests. Please try again in an hour.")
            response = self.form_invalid(form)
            response.status_code = 429
            return response
        return super().post(request, *args, **kwargs)

    def form_valid(self, form):
        try:
            return super().form_valid(form)
        except Exception:
            logger.exception("Password reset email failed")
            form.add_error("email", "We could not send the email. Ask your parish administrator for a temporary password.")
            return self.form_invalid(form)


class ResetConfirmView(PasswordResetConfirmView):
    template_name = "auth/reset_confirm.html"
    form_class = ResetConfirmForm
    success_url = reverse_lazy("accounts:password_reset_complete")
    post_reset_login = False
    token_generator = reset_token_generator

    def form_valid(self, form):
        from access_control.context import activate_request_context
        activate_request_context(form.user, self.request)
        response = super().form_valid(form)
        User.objects.filter(pk=form.user.pk).update(must_change_password=False)
        record(form.user, "password_reset", "User", form.user.full_name, "Reset by email link")
        return response


class ChangePasswordView(PasswordChangeView):
    template_name = "auth/password_change.html"
    form_class = ChangePasswordForm
    success_url = reverse_lazy("core:dashboard")

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["forced"] = self.request.user.must_change_password
        return ctx

    def form_valid(self, form):
        response = super().form_valid(form)
        user = self.request.user
        if user.must_change_password:
            user.must_change_password = False
            user.save(update_fields=["must_change_password"])
        record(user, "password_reset", "User", user.full_name, "Changed own password")
        if user.is_superuser:
            response["Location"] = reverse("core:start")
        messages.success(self.request, "Password updated.")
        return response


@login_required
def profile(request):
    form = ProfileForm(request.POST or None, instance=request.user)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Profile updated.")
        return redirect("accounts:profile")
    return render(request, "auth/profile.html", {"form": form})


def filtered_users(request):
    qs = visible_users(request.user)
    q = request.GET.get("q", "").strip()
    for term in q.split():
        qs = qs.filter(
            Q(first_name__icontains=term)
            | Q(last_name__icontains=term)
            | Q(email__icontains=term)
            | Q(phone__icontains=term)
            | Q(position__icontains=term)
        )
    kind = request.GET.get("kind", "all")
    if kind == "clergy":
        qs = qs.filter(user_type="clergy")
    elif kind in ("council", "parish_council"):
        qs = qs.filter(user_type="parish_council")
    elif kind in ("staff", "lay"):
        qs = qs.filter(user_type="staff")
    role = parse_uuid(request.GET.get("role"))
    if role:
        qs = qs.filter(pk__in=member_ids(request.user.parish, role_id=role))
    station = parse_uuid(request.GET.get("station"))
    place = request.GET.get("station")
    if place == "main" or station:
        everywhere = member_ids(request.user.parish, outstations__isnull=True, main_church_access=False)
        chosen = {"main_church_access": True} if place == "main" else {"outstations__id": station}
        qs = qs.filter(Q(pk__in=member_ids(request.user.parish, **chosen)) | Q(pk__in=everywhere))
    status = request.GET.get("status", "")
    if status == "active":
        qs = qs.filter(is_active=True)
    elif status == "inactive":
        qs = qs.filter(is_active=False)
    return qs.order_by("last_name", "first_name")


@require("users.view")
def user_list(request):
    parish = current_parish(request.user)
    page = Paginator(filtered_users(request), PAGE_SIZE).get_page(request.GET.get("page"))
    bind_all(page.object_list, parish)
    stats = visible_users(request.user).aggregate(
        total=Count("pk"),
        clergy=Count("pk", filter=Q(user_type="clergy")),
        council=Count("pk", filter=Q(user_type="parish_council")),
        staff=Count("pk", filter=Q(user_type="staff")),
        inactive=Count("pk", filter=Q(is_active=False)),
    )
    ctx = {
        "page": page,
        "stats": stats,
        "filters": request.GET,
        "roles": Role.available(parish),
        "stations": Outstation.objects.filter(parish=parish) if parish else [],
        "parish": parish,
    }
    if is_htmx(request) and request.headers.get("HX-Target") == "user-list":
        return render(request, "users/_list.html", ctx)
    return render(request, "users/list.html", ctx)


def get_user(request, pk):
    user = get_object_or_404(visible_users(request.user), pk=pk)
    return bind_all([user], request.user.parish)[0]


@require("users.view")
def user_detail(request, pk):
    from access_control.policies import has_permission
    target = get_user(request, pk)
    ctx = {
        "person": target,
        "manageable": request.user.can_manage(target) and has_permission(request.user, "users.edit"),
        "deletable": request.user.can_manage(target) and has_permission(request.user, "users.delete"),
        "is_self": target.pk == request.user.pk,
    }
    return render(request, "users/_detail.html", ctx)


@require("users.create")
def user_create(request):
    parish = current_parish(request.user)
    if parish is None:
        return fail("Create the parish before adding users.")
    if request.method == "POST":
        form = UserForm(request.POST, actor=request.user, parish=parish)
        if form.is_valid():
            user = form.save(commit=False)
            password = temp_password()
            user.set_password(password)
            user.must_change_password = True
            user.parish = parish
            user.save()
            form.save_m2m()
            record(request.user, "created", "User", user.full_name, user.standing)
            if form.created_role:
                record(request.user, "created", "Role", form.created_role.name, "Created from the user form")
            response = render(request, "users/_credentials.html", {"person": user, "password": password, "created": True})
            response["HX-Trigger"] = toast_header(f"{user.full_name} added.", refreshUsers={})
            return response
    else:
        form = UserForm(actor=request.user, parish=parish, initial={"is_active": True})
    return render(request, "users/_form.html", {"form": form, "title": "Add user", "action": reverse("accounts:user_create")})


@require("users.edit")
def user_edit(request, pk):
    target = get_user(request, pk)
    if not request.user.can_manage(target):
        return forbidden(request)
    parish = target.parish or current_parish(request.user)
    form = UserForm(request.POST or None, instance=target, actor=request.user, parish=parish)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        record(request.user, "updated", "User", user.full_name, user.standing)
        if form.created_role:
            record(request.user, "created", "Role", form.created_role.name, "Created from the user form")
        return done(f"{user.full_name} updated.", refreshUsers={})
    return render(
        request,
        "users/_form.html",
        {"form": form, "title": "Edit user", "action": reverse("accounts:user_edit", args=[pk]), "person": target},
    )


@require("users.edit")
def user_toggle_active(request, pk):
    from access_control.policies import has_permission
    if request.method != "POST":
        return fail("Invalid request.")
    target = get_user(request, pk)
    if not request.user.can_manage(target) or target.pk == request.user.pk:
        return forbidden(request)
    if target.is_active and is_last_admin(target):
        return fail("This is the only active Parish Admin. Assign another admin first.")
    target.is_active = not target.is_active
    target.save(update_fields=["is_active", "updated_at"])
    record(request.user, "activated" if target.is_active else "deactivated", "User", target.full_name)
    ctx = {
        "person": target,
        "manageable": True,
        "deletable": has_permission(request.user, "users.delete"),
        "is_self": False,
    }
    response = render(request, "users/_detail.html", ctx)
    state = "reactivated" if target.is_active else "deactivated"
    response["HX-Trigger"] = toast_header(f"{target.full_name} {state}.", refreshUsers={})
    return response


@require("users.edit")
def user_reset_password(request, pk):
    target = get_user(request, pk)
    if not request.user.can_manage(target) or target.pk == request.user.pk:
        return forbidden(request)
    if request.method == "POST":
        method = request.POST.get("method")
        if method == "email":
            form = PasswordResetForm({"email": target.email})
            if form.is_valid():
                form.save(
                    request=request,
                    use_https=request.is_secure(),
                    email_template_name="emails/password_reset_email.txt",
                    subject_template_name="emails/password_reset_subject.txt",
                    token_generator=reset_token_generator,
                )
            record(request.user, "password_reset", "User", target.full_name, "Reset link emailed")
            return done(f"Reset link sent to {target.email}.")
        password = temp_password()
        target.set_password(password)
        target.must_change_password = True
        target.save(update_fields=["password", "must_change_password", "updated_at"])
        record(request.user, "password_reset", "User", target.full_name, "Temporary password issued")
        return render(request, "users/_credentials.html", {"person": target, "password": password, "created": False})
    return render(request, "users/_reset.html", {"person": target})


@require("users.delete")
def user_delete(request, pk):
    target = get_user(request, pk)
    if not request.user.can_manage(target) or target.pk == request.user.pk:
        return forbidden(request)
    if request.method == "POST":
        if is_last_admin(target):
            return fail("This is the only active Parish Admin. Assign another admin first.")
        name = target.full_name
        record(request.user, "deleted", "User", name, target.standing)
        target.delete()
        return done(f"{name} deleted.", refreshUsers={})
    return render(request, "users/_delete.html", {"person": target})


def role_matrix(selected, locked):
    rows = []
    for key, label in MODULES:
        allowed = {op for op, _ in module_ops(key)}
        cells = []
        for op, op_label in OPS:
            code = f"{key}.{op}"
            cells.append({"code": code, "label": op_label, "present": op in allowed, "checked": code in selected})
        rows.append({"key": key, "label": label, "cells": cells})
    return rows


@require("roles.view")
def role_list(request):
    roles = Role.available(request.user.parish).annotate(
        user_count=Count("memberships", filter=Q(memberships__parish=request.user.parish))
    ).order_by("-grants_all", "name")
    return render(request, "roles/list.html", {"roles": roles})


def role_form_response(request, form, title, action, role=None):
    selected = set(form["perm"].value() or [])
    locked = bool(role and role.grants_all)
    return render(
        request,
        "roles/_form.html",
        {"form": form, "title": title, "action": action, "matrix": role_matrix(selected, locked), "locked": locked, "role": role},
    )


@require("roles.create")
def role_create(request):
    form = RoleForm(request.POST or None, actor=request.user)
    if request.method == "POST" and form.is_valid():
        form.instance.parish = request.user.parish
        role = form.save()
        record(request.user, "created", "Role", role.name)
        return done(f"{role.name} created.", refreshRoles={})
    return role_form_response(request, form, "New role", reverse("accounts:role_create"))


@require("roles.edit")
def role_edit(request, pk):
    role = get_object_or_404(Role.available(request.user.parish), pk=pk)
    original = None
    if role.parish_id is None and not request.user.is_superuser:
        parish = request.user.parish
        if role.grants_all or not request.user.is_parish_admin or not parish:
            return fail("Only a Parish Admin can change a default role.")
        # Save the change as this parish's own copy, leaving other parishes alone.
        original = role
        role = Role(parish=parish, name=original.name, description=original.description,
                    permissions=sorted(original.codes), is_system=True)
    form = RoleForm(request.POST or None, instance=role, actor=request.user)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            role = form.save()
            if original:
                ParishMembership.objects.filter(parish=role.parish, role=original).update(role=role)
                User.objects.filter(parish=role.parish, role=original).update(role=role)
        record(request.user, "updated", "Role", role.name)
        return done(f"{role.name} updated.", refreshRoles={})
    return role_form_response(request, form, "Edit role", reverse("accounts:role_edit", args=[pk]), role)


@require("roles.delete")
def role_delete(request, pk):
    role = get_object_or_404(Role.available(request.user.parish).annotate(user_count=Count("memberships")), pk=pk)
    if role.parish_id is None and not request.user.is_superuser:
        return fail("Shared roles cannot be deleted.")
    if role.is_system:
        return fail("System roles cannot be deleted.")
    if request.method == "POST":
        if role.user_count:
            return fail(f"Reassign the {role.user_count} user(s) with this role first.")
        name = role.name
        record(request.user, "deleted", "Role", name)
        role.delete()
        return done(f"{name} deleted.", refreshRoles={})
    return render(request, "roles/_delete.html", {"role": role})


@require("logs.view")
def log_list(request):
    qs = ActivityLog.objects.select_related("actor")
    if request.user.parish_id or not request.user.is_superuser:
        qs = qs.filter(parish=request.user.parish)
    action = request.GET.get("action", "")
    if action in dict(ActivityLog.ACTIONS):
        qs = qs.filter(action=action)
    page = Paginator(qs, LOG_PAGE_SIZE).get_page(request.GET.get("page"))
    ctx = {"page": page, "actions": ActivityLog.ACTIONS, "filters": request.GET}
    if is_htmx(request) and request.headers.get("HX-Target") == "log-list":
        return render(request, "logs/_list.html", ctx)
    return render(request, "logs/list.html", ctx)


@login_required
def switch_parish(request):
    if request.method == "POST":
        chosen = parse_uuid(request.POST.get("parish"))
        if any(p.pk == chosen for p in request.user.parish_choices):
            request.session["parish_id"] = str(chosen)
            if request.POST.get("to") == "finance":
                return redirect("finance:dashboard")
    return redirect("core:dashboard")
