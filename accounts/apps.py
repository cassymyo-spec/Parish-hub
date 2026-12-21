from django.apps import AppConfig
from django.db.models.signals import post_migrate


def seed_roles(sender, **kwargs):
    from .permissions import DEFAULT_ROLES
    from .models import Role

    for spec in DEFAULT_ROLES:
        Role.objects.get_or_create(
            name=spec["name"],
            parish=None,
            defaults={
                "description": spec["description"],
                "permissions": sorted(spec["permissions"]),
                "grants_all": spec.get("grants_all", False),
                "is_system": True,
            },
        )


class AccountsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "accounts"

    def ready(self):
        from django.contrib.auth.signals import user_logged_in

        from .services import log_login

        post_migrate.connect(seed_roles, sender=self)
        user_logged_in.connect(log_login)
