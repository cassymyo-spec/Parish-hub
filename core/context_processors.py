from django.contrib.messages import get_messages
from django.urls import reverse


NAV = [
    ("core:dashboard", "Dashboard", "layout-dashboard", None),
    ("accounts:user_list", "Users", "users", "users.view"),
    ("core:parish", "Parish", "church", "parish.view"),
    ("accounts:log_list", "Activity", "history", "logs.view"),
]


def shell(request):
    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated:
        return {}
    from accounts.services import current_parish

    match = getattr(request, "resolver_match", None)
    current = f"{match.app_name}:{match.url_name}" if match else ""
    section = current.split("_")[0] if current else ""
    items = []
    for name, label, icon, code in NAV:
        if code and not user.can(code):
            continue
        prefix = name.split("_")[0]
        active = current == name or (name != "core:dashboard" and section == prefix)
        if name == "accounts:user_list" and section == "accounts:role":
            active = True
        items.append({"url": reverse(name), "label": label, "icon": icon, "active": active})
    flash = [{"message": str(m.message), "type": m.level_tag or "info"} for m in get_messages(request)]
    return {"nav_items": items, "current_parish": current_parish(user), "flash": flash}
