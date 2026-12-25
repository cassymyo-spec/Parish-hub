from getpass import getpass

from django.core.management.base import BaseCommand, CommandError

from access_control.context import tenant_context
from accounts.models import Role, User
from core.models import Deanery, Diocese, Outstation, Parish


class Command(BaseCommand):
    help = "Create the first parish, its outstations and a Parish Admin."

    def add_arguments(self, parser):
        parser.add_argument("--parish", required=True)
        parser.add_argument("--diocese", default="Unassigned Diocese")
        parser.add_argument("--deanery", default="Unassigned Deanery")
        parser.add_argument("--email", required=True)
        parser.add_argument("--first-name", required=True)
        parser.add_argument("--last-name", required=True)
        parser.add_argument("--password")
        parser.add_argument("--outstation", action="append", default=[])
        parser.add_argument("--clergy-title", choices=[c for c, _ in User.CLERGY_TITLES])

    def handle(self, *args, **options):
        # PostgreSQL row-level security hides tenant tables from commands without a context.
        with tenant_context(platform_admin=True):
            self.run(*args, **options)

    def run(self, *args, **opts):
        password = opts["password"] or getpass("Password: ")
        if not password:
            raise CommandError("A password is required.")
        diocese, _ = Diocese.objects.get_or_create(name=opts["diocese"].strip())
        deanery, _ = Deanery.objects.get_or_create(
            diocese=diocese, name=opts["deanery"].strip()
        )
        parish = Parish.objects.filter(name=opts["parish"]).first()
        if parish is None:
            parish = Parish.objects.create(
                name=opts["parish"], diocese=diocese, deanery=deanery
            )
        elif parish.deanery_id and parish.deanery_id != deanery.pk:
            raise CommandError(
                "A parish with that name already exists in another deanery."
            )
        else:
            parish.deanery = deanery
            parish.diocese = diocese
            parish.save()
        for name in opts["outstation"]:
            Outstation.objects.get_or_create(parish=parish, name=name)
        role = Role.objects.get(name="Parish Admin", parish=None)
        email = opts["email"].lower()
        if User.objects.filter(email=email).exists():
            raise CommandError("A user with that email already exists.")
        title = opts["clergy_title"] or ""
        User.objects.create_user(
            email,
            password,
            first_name=opts["first_name"],
            last_name=opts["last_name"],
            parish=parish,
            role=role,
            user_type="clergy" if title else "staff",
            clergy_title=title,
            is_staff=True,
        )
        self.stdout.write(self.style.SUCCESS(f"Created {parish.name} with admin {email}"))
