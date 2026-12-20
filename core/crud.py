"""Small modal-CRUD engine shared by the record apps (people, sacraments).

One Resource gives a list page (search, filters, paging), a detail modal,
create/edit modals and a delete confirmation, all behind the same permission
codes, parish scoping and activity log used by Users.
"""
from django import forms
from django.db.models import Q
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import ProtectedError, Q
from django.shortcuts import get_object_or_404, render
from django.urls import path, reverse

from accounts.forms import StyledMixin
from accounts.permissions import is_htmx, require
from accounts.services import current_parish, record
from accounts.views import done, fail

from .models import Outstation

PAGE_SIZE = 15


def restricted_outstations(user):
    """Outstation ids a user is limited to; empty means no outstation limit."""
    if user.is_superuser or user.is_parish_admin:
        return []
    return user.outstation_ids


def location_q(user, field="outstation"):
    """Filter for the locations a user may see, or None when they may see all of them."""
    if user.is_superuser or user.is_parish_admin:
        return None
    ids = user.outstation_ids
    main = user.main_church_access
    if not ids and not main:
        return None
    q = Q(**{f"{field}__in": ids})
    if main:
        q |= Q(**{f"{field}__isnull": True})
    return q


def scope_outstation(qs, user, field="outstation"):
    q = location_q(user, field)
    return qs.filter(q) if q is not None else qs


class DateInput(forms.DateInput):
    input_type = "date"

    def __init__(self, **kwargs):
        super().__init__(format="%Y-%m-%d", **kwargs)


class ScopedForm(StyledMixin, forms.ModelForm):
    def __init__(self, *args, parish=None, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.parish = parish
        self.user = user

    def radio(self, name, empty=None):
        """Show a choice field as tappable chips instead of a dropdown."""
        field = self.fields[name]
        field.widget = forms.RadioSelect()
        if empty is not None and getattr(field, "empty_label", None) is not None:
            field.empty_label = empty
        field.widget.choices = field.choices

    def limit_outstations(self, name="outstation"):
        qs = Outstation.objects.filter(parish=self.parish, is_active=True)
        field = self.fields[name]
        field.label = "Location"
        field.empty_label = "Main church"
        if self.user and location_q(self.user) is not None:
            qs = qs.filter(pk__in=self.user.outstation_ids)
            if not self.user.main_church_access:
                field.empty_label = None
                field.required = True
        field.queryset = qs


class Resource:
    def __init__(
        self,
        *,
        key,
        ns,
        prefix,
        model,
        form,
        perm,
        label,
        plural,
        subtitle,
        queryset,
        rows_template,
        detail_template,
        layout,
        search=(),
        filters_template=None,
        apply_filters=None,
        extras=None,
        tabs=None,
        initial=None,
        prepare=None,
        detail_ctx=None,
        form_size="modal-lg",
        heading=None,
        tab_active="",
        delete_note="",
        protected_msg="This record is linked to other records and cannot be deleted.",
        search_hint="Search",
    ):
        self.__dict__.update(locals())
        del self.__dict__["self"]

    # urls ---------------------------------------------------------------
    def url(self, name, pk=None):
        return reverse(f"{self.ns}:{self.key}_{name}", args=[pk] if pk else [])

    @property
    def create_perm(self):
        return f"{self.perm}.create"

    @property
    def list_url(self):
        return self.url("list")

    @property
    def create_url(self):
        return self.url("create")

    def urls(self):
        k, p = self.key, self.prefix
        return [
            path(f"{p}/", self._wrap("view", self.list_view), name=f"{k}_list"),
            path(f"{p}/new/", self._wrap("create", self.create_view), name=f"{k}_create"),
            path(f"{p}/<uuid:pk>/", self._wrap("view", self.detail_view), name=f"{k}_detail"),
            path(f"{p}/<uuid:pk>/edit/", self._wrap("edit", self.edit_view), name=f"{k}_edit"),
            path(f"{p}/<uuid:pk>/delete/", self._wrap("delete", self.delete_view), name=f"{k}_delete"),
        ]

    def _wrap(self, op, view):
        return require(f"{self.perm}.{op}")(view)

    # helpers ------------------------------------------------------------
    def scoped(self, request):
        parish = current_parish(request.user)
        if parish is None:
            return self.model.objects.none(), None
        return self.queryset(request.user, parish), parish

    def get(self, request, pk):
        qs, _ = self.scoped(request)
        return get_object_or_404(qs, pk=pk)

    # hooks for resources that save more than one form at a time ----------
    extra_template = None

    def make_extra(self, request, parish, obj):
        return None

    def save_extra(self, extra, instance, request, parish):
        pass

    # views --------------------------------------------------------------
    def list_view(self, request):
        qs, parish = self.scoped(request)
        for term in request.GET.get("q", "").split():
            cond = Q()
            for field in self.search:
                cond |= Q(**{f"{field}__icontains": term})
            qs = qs.filter(cond)
        if self.apply_filters:
            qs = self.apply_filters(request, qs)
        ctx = {
            "cfg": self,
            "parish": parish,
            "filters": request.GET,
            "list_url": self.list_url,
            "stations": Outstation.objects.filter(parish=parish, is_active=True) if parish else [],
        }
        if self.extras:
            ctx.update(self.extras(request, parish))
        ctx["page"] = Paginator(qs, PAGE_SIZE).get_page(request.GET.get("page"))
        if is_htmx(request) and request.headers.get("HX-Target") == "crud-list":
            return render(request, self.rows_template, ctx)
        return render(request, "crud/list.html", ctx)

    def detail_view(self, request, pk):
        obj = self.get(request, pk)
        ctx = {"cfg": self, "obj": obj}
        if self.detail_ctx:
            ctx.update(self.detail_ctx(request, obj))
        return render(request, self.detail_template, ctx)

    def create_view(self, request):
        return self._form(request, None)

    def edit_view(self, request, pk):
        return self._form(request, self.get(request, pk))

    def _form(self, request, obj):
        parish = current_parish(request.user)
        if parish is None:
            return fail("Set up the parish first.")
        creating = obj is None
        initial = self.initial(request, parish) if creating and self.initial else None
        data = request.POST if request.method == "POST" else None
        files = request.FILES if request.method == "POST" else None
        form = self.form(data, files, instance=obj, parish=parish, user=request.user, initial=initial)
        extra = self.make_extra(request, parish, obj)
        if request.method == "POST":
            form_ok = form.is_valid()
            extra_ok = extra.is_valid() if extra is not None else True
            if form_ok and extra_ok:
                with transaction.atomic():
                    instance = form.save(commit=False)
                    instance.parish = parish
                    if self.prepare:
                        self.prepare(instance, request)
                    instance.save()
                    form.save_m2m()
                    if extra is not None:
                        self.save_extra(extra, instance, request, parish)
                record(request.user, "created" if creating else "updated", self.label.title(), str(instance))
                for label, name in getattr(form, "created", []):
                    record(request.user, "created", label, name, f"Added from the {self.label} form")
                return done(f"{instance} {'added' if creating else 'updated'}.", refreshList={})
        layout = []
        for row in self.layout:
            if isinstance(row, str):
                layout.append({"heading": row, "rows": []})
            else:
                if not layout:
                    layout.append({"heading": "", "rows": []})
                layout[-1]["rows"].append([form[name] for name in row])
        action = self.url("create") if creating else self.url("edit", obj.pk)
        title = f"Add {self.label}" if creating else f"Edit {self.label}"
        ctx = {"cfg": self, "form": form, "layout": layout, "action": action, "title": title, "extra": extra, "obj": obj}
        return render(request, "crud/_form.html", ctx)

    def delete_view(self, request, pk):
        obj = self.get(request, pk)
        action = self.url("delete", pk)
        if request.method == "POST":
            name = str(obj)
            try:
                obj.delete()
            except ProtectedError:
                return fail(self.protected_msg)
            record(request.user, "deleted", self.label.title(), name)
            return done(f"{name} deleted.", refreshList={})
        return render(request, "crud/_delete.html", {"cfg": self, "obj": obj, "action": action})
