from django.contrib.messages import get_messages
from django.urls import reverse


NAV = [
    ("core:dashboard", "Dashboard", "layout-dashboard", None),
    ("people:congregant_list", "Congregants", "users-round", "congregants.view", "people"),
    ("sacraments:baptism_list", "Sacraments", "book-open", "sacraments.view", "sacraments"),
    ("finance:dashboard", "Finance", "wallet", "finance.view", "finance"),
    ("guilds:list", "Guilds", "users", "guilds.view", "guilds"),
    ("accounts:user_list", "Users", "shield-check", "users.view"),
    ("core:parish", "Parish", "church", "parish.view"),
    ("accounts:log_list", "Activity", "history", "logs.view"),
    ("governance:list", "Leadership", "users-round", "governance.view"),
    ("meetings:list", "Meetings", "calendar-days", "meetings.view", "meetings"),
    ("records:list", "Documents", "folder-open", "records.view", "records"),
    ("communications:list", "Communications", "send", "communications.view", "communications"),
    ("communications:inbox", "My inbox", "inbox", None),
    ("core:settings", "Settings", "settings", "settings.view"),
]


def shell(request):
    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated:
        return {}
    from accounts.services import current_parish

    from access_control.policies import has_permission
    match = getattr(request, "resolver_match", None)
    current = f"{match.app_name}:{match.url_name}" if match else ""
    section = current.split("_")[0] if current else ""
    items = []
    app = match.app_name if match else ""
    for name, label, icon, code, *ns in NAV:
        if code and not has_permission(user, code):
            continue
        prefix = name.split("_")[0]
        active = current == name or (name != "core:dashboard" and section == prefix)
        if name == "core:parish":
            active = current in ("core:parish", "core:parish_edit")
        if ns:
            active = app == ns[0]
        if name == "accounts:user_list" and section == "accounts:role":
            active = True
        items.append({"url": reverse(name), "label": label, "icon": icon, "active": active})
    if not has_permission(user, "finance.view") and has_permission(user, "guild_finance.view"):
        items.insert(1, {"url": reverse("guilds:mine"), "label": "Guild finance", "icon": "wallet", "active": current == "guilds:mine"})
    has_diocese_scope = user.is_superuser or user.dioceses.exists() or user.organization_memberships.filter(is_active=True).exists()
    if has_diocese_scope:
        items.insert(1, {"url": reverse("core:diocese"), "label": "Diocese", "icon": "landmark", "active": current == "core:diocese"})
    if user.is_superuser:
        items.insert(1, {"url": reverse("core:parishes"), "label": "Parishes", "icon": "layers", "active": current.startswith(("core:parish_", "core:parishes", "core:deanery", "core:overseer"))})
        items.insert(0, {"url": reverse("core:start"), "label": "Control centre", "icon": "home", "active": current == "core:start"})
    flash = [{"message": str(m.message), "type": m.level_tag or "info"} for m in get_messages(request)]
    return {"nav_items": items, "current_parish": current_parish(user), "flash": flash}
