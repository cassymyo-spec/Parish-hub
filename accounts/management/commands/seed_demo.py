from django.core.management.base import BaseCommand

from accounts.models import Role, User
from core.models import Outstation, Parish

PASSWORD = "Parish2026!"

PEOPLE = [
    ("Michael", "Moyo", "fr.moyo@stpauls.test", "Parish Admin", "parish_priest", "", []),
    ("Tendai", "Chikwanha", "fr.tendai@stpauls.test", "Parish Priest", "assistant_priest", "", []),
    ("Joseph", "Ndlovu", "dcn.ndlovu@stpauls.test", "Parish Priest", "deacon", "", ["Bvirindi"]),
    ("Grace", "Mutasa", "grace@stpauls.test", "Secretary", "", "Parish Secretary", []),
    ("Farai", "Sibanda", "farai@stpauls.test", "Treasurer", "", "Treasurer", []),
    ("Rudo", "Makoni", "rudo@stpauls.test", "Outstation Leader", "", "Catechist", ["St Luke"]),
]


class Command(BaseCommand):
    help = "Create a demo parish with sample users."

    def handle(self, *args, **opts):
        parish, _ = Parish.objects.get_or_create(name="St Paul's Parish", defaults={"diocese": "Mutare"})
        stations = {n: Outstation.objects.get_or_create(parish=parish, name=n)[0] for n in ["Bvirindi", "St Luke", "St Joseph"]}
        for first, last, email, role, title, position, outs in PEOPLE:
            if User.objects.filter(email=email).exists():
                continue
            user = User.objects.create_user(
                email,
                PASSWORD,
                first_name=first,
                last_name=last,
                parish=parish,
                role=Role.objects.get(name=role),
                is_clergy=bool(title),
                clergy_title=title,
                position=position,
            )
            user.outstations.set([stations[o] for o in outs])
        self.stdout.write(self.style.SUCCESS(f"Demo data ready. Password for all users: {PASSWORD}"))
