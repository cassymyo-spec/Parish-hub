import json
from functools import wraps

from django.http import HttpResponse
from django.shortcuts import render

MODULES = [
    ("users", "Users"),
    ("roles", "Roles"),
    ("parish", "Parish and outstations"),
    ("congregants", "Congregants"),
    ("families", "Families and sections"),
    ("sacraments", "Sacraments"),
    ("certificates", "Certificates"),
    ("finance", "Parish finance"),
    ("guild_finance", "Own guild finance"),
    ("guilds", "Guilds"),
    ("governance", "Leadership and governance"),
    ("meetings", "Meetings and resolutions"),
    ("records", "Documents and records"),
    ("communications", "Communication and notifications"),
    ("reports", "Reports"),
    ("logs", "Activity log"),
    ("settings", "Settings"),
]

OPS = [("view", "View"), ("create", "Create"), ("edit", "Edit"), ("delete", "Delete")]

VIEW_ONLY = {"reports", "logs"}
VIEW_EDIT = {"settings"}


def module_ops(module):
    if module in VIEW_ONLY:
        return [op for op in OPS if op[0] == "view"]
    if module in VIEW_EDIT:
        return [op for op in OPS if op[0] in ("view", "edit")]
    if module == "guild_finance":
        return [op for op in OPS if op[0] != "delete"]
    return OPS


ALL_CODES = [f"{m}.{op}" for m, _ in MODULES for op, _ in module_ops(m)]
CODE_LABELS = {f"{m}.{op}": f"{ml} {opl.lower()}" for m, ml in MODULES for op, opl in module_ops(m)}


OVERSIGHT_CODES = {
    f"{m}.view" for m in ("finance", "reports", "parish", "congregants", "families", "sacraments", "guilds", "governance", "meetings", "records", "communications")
}


def grant(modules, ops):
    return {f"{m}.{o}" for m in modules for o in ops if f"{m}.{o}" in ALL_CODES}


_records = ["congregants", "families", "sacraments", "certificates", "guilds"]
_crud = ["view", "create", "edit", "delete"]
_view_all = {c for c in ALL_CODES if c.endswith(".view") and c != "settings.view"}
_secretary = grant(["congregants", "families", "guilds", "communications"], _crud)
_treasurer_base = {"congregants.view", "governance.view"}

# Defaults only: a Parish Admin can edit any of these (except full access) for their parish.
DEFAULT_ROLES = [
    {
        "name": "Parish Admin",
        "description": "Full access to everything in the parish.",
        "permissions": set(ALL_CODES),
        "grants_all": True,
    },
    {
        "name": "Parish Priest",
        "description": "Oversees parish records and finances. Cannot delete users or edit roles.",
        "permissions": set(ALL_CODES)
        - {"users.delete", "roles.create", "roles.edit", "roles.delete", "parish.delete", "settings.view", "settings.edit"},
    },
    {"name": "Chairman", "description": "Sees everything. Changes nothing.", "permissions": _view_all},
    {"name": "Vice Chairman", "description": "Sees everything. Changes nothing.", "permissions": _view_all},
    {"name": "Secretary", "description": "Manages congregants, families, guilds and communications.", "permissions": _secretary},
    {"name": "Vice Secretary", "description": "Manages congregants, families, guilds and communications.", "permissions": _secretary},
    {
        "name": "Parish Treasurer",
        "description": "Manages parish finances. Views congregants and leadership.",
        "permissions": grant(["finance"], _crud) | _treasurer_base,
    },
    {
        "name": "Guild Treasurer",
        "description": "Manages money for their own guild. Views congregants and leadership.",
        "permissions": grant(["guild_finance"], _crud) | _treasurer_base,
    },
    {
        "name": "Committee Member",
        "description": "Read only. No finances, users or settings.",
        "permissions": grant(_records + ["governance", "meetings", "records", "communications"], ["view"]) | {"parish.view"},
    },
    {
        "name": "Outstation Leader",
        "description": "Manages congregant and family records for assigned outstations.",
        "permissions": grant(["congregants", "families", "guilds"], ["view", "create", "edit"])
        | {"sacraments.view", "certificates.view", "parish.view", "governance.view", "meetings.view", "meetings.create", "meetings.edit", "records.view", "records.create", "records.edit", "communications.view", "communications.create", "communications.edit"},
    },
    {
        "name": "Read only",
        "description": "Can view records and reports. Cannot change anything.",
        "permissions": grant(_records, ["view"]) | {"reports.view", "parish.view", "governance.view", "meetings.view", "records.view", "communications.view"},
    },
]


def toast_header(message, kind="success", **events):
    payload = {"toast": {"message": message, "type": kind}}
    payload.update(events)
    return json.dumps(payload)


def is_htmx(request):
    return request.headers.get("HX-Request") == "true"


def forbidden(request):
    if is_htmx(request):
        return HttpResponse(
            status=204,
            headers={"HX-Trigger": toast_header("You do not have permission to do that.", "error")},
        )
    return render(request, "403.html", status=403)


def require(code):
    def decorator(view):
        @wraps(view)
        def wrapped(request, *args, **kwargs):
            if not request.user.is_authenticated:
                if is_htmx(request):
                    return HttpResponse(status=204, headers={"HX-Redirect": "/login/"})
                from django.contrib.auth.views import redirect_to_login

                return redirect_to_login(request.get_full_path())
            from access_control.policies import has_permission
            if not has_permission(request.user, code):
                return forbidden(request)
            return view(request, *args, **kwargs)

        return wrapped

    return decorator
