from django.core.management.base import BaseCommand, CommandError

from accounts.models import ParishMembership, Role, User
from core.models import Diocese, Parish


class Command(BaseCommand):
    help = "Add a user to a parish or link a parish to a diocese."

    def add_arguments(self, parser):
        parser.add_argument("--email")
        parser.add_argument("--parish")
        parser.add_argument("--role", default="Read only")
        parser.add_argument("--diocese")

    def handle(self, *args, **opts):
        try:
            user = User.objects.get(email=opts["email"].lower()) if opts["email"] else None
            parish = Parish.objects.get(name=opts["parish"]) if opts["parish"] else None
            role = Role.available(parish).get(name=opts["role"])
        except (User.DoesNotExist, Parish.DoesNotExist, Role.DoesNotExist) as exc:
            raise CommandError(str(exc))
        diocese = Diocese.objects.get_or_create(name=opts["diocese"])[0] if opts["diocese"] else None
        if parish and diocese:
            parish.diocese = diocese
            parish.save(update_fields=["diocese", "updated_at"])
        if user and diocese and not parish:
            diocese.overseers.add(user)
        if user and parish:
            ParishMembership.objects.update_or_create(user=user, parish=parish, defaults={"role": role, "is_active": True})
        self.stdout.write(self.style.SUCCESS("Done"))
