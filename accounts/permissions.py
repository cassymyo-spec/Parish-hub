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
    ("finance", "Finance"),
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
    return OPS


ALL_CODES = [f"{m}.{op}" for m, _ in MODULES for op, _ in module_ops(m)]
CODE_LABELS = {f"{m}.{op}": f"{ml} {opl.lower()}" for m, ml in MODULES for op, opl in module_ops(m)}


OVERSIGHT_CODES = {
    f"{m}.view" for m in ("finance", "reports", "parish", "congregants", "families", "sacraments", "guilds", "governance", "meetings", "records", "communications")
}


def grant(modules, ops):
    return {f"{m}.{o}" for m in modules for o in ops if f"{m}.{o}" in ALL_CODES}


_records = ["congregants", "families", "sacraments", "certificates", "guilds"]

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
    {
        "name": "Secretary",
        "description": "Maintains congregant records, sacraments and certificates.",
        "permissions": grant(_records, ["view", "create", "edit"]) | {"users.view", "reports.view", "parish.view", "governance.view", "meetings.view", "meetings.create", "meetings.edit", "records.view", "records.create", "records.edit", "communications.view", "communications.create", "communications.edit"},
    },
    {
        "name": "Treasurer",
        "description": "Records and reviews parish finances.",
        "permissions": grant(["finance"], ["view", "create", "edit", "delete"]) | {"reports.view", "congregants.view", "parish.view", "governance.view", "meetings.view", "records.view", "communications.view"},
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
