from django.core.management.base import BaseCommand

from access_control.context import tenant_context
from accounts.models import Role, User
from datetime import date

from core.models import Deanery, Diocese, Outstation, Parish
from people.models import Congregant, Family, Section
from sacraments.models import Baptism, Confirmation, Marriage

PASSWORD = "Parish2026!"

PEOPLE = [
    ("Michael", "Moyo", "fr.moyo@stpauls.test", "Parish Admin", "parish_priest", "", []),
    ("Tendai", "Chikwanha", "fr.tendai@stpauls.test", "Parish Priest", "assistant_priest", "", []),
    ("Joseph", "Ndlovu", "dcn.ndlovu@stpauls.test", "Parish Priest", "deacon", "", ["Bvirindi"]),
    ("Grace", "Mutasa", "grace@stpauls.test", "Secretary", "", "Parish Secretary", []),
    ("Farai", "Sibanda", "farai@stpauls.test", "Parish Treasurer", "", "Treasurer", []),
    ("Rudo", "Makoni", "rudo@stpauls.test", "Outstation Leader", "", "Catechist", ["St Luke"]),
]


class Command(BaseCommand):
    help = "Create a demo parish with sample users."

    def handle(self, *args, **options):
        # PostgreSQL row-level security hides tenant tables from commands without a context.
        with tenant_context(platform_admin=True):
            self.run(*args, **options)

    def run(self, *args, **opts):
        diocese, _ = Diocese.objects.get_or_create(name="Mutare")
        deanery, _ = Deanery.objects.get_or_create(diocese=diocese, name="Mutare Deanery")
        parish, _ = Parish.objects.get_or_create(
            name="St Paul's Parish",
            defaults={"diocese": diocese, "deanery": deanery},
        )
        if not parish.deanery_id:
            parish.deanery = deanery
            parish.diocese = diocese
            parish.save()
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
                user_type="clergy" if title else "staff",
                clergy_title=title,
                position=position,
            )
            user.outstations.set([stations[o] for o in outs])
        self.seed_people(parish, stations)
        self.stdout.write(self.style.SUCCESS(f"Demo data ready. Password for all users: {PASSWORD}"))

    def seed_people(self, parish, stations):
        if Congregant.objects.filter(parish=parish).exists():
            return
        secs = {
            "Sacred Heart": Section.objects.create(parish=parish, name="Sacred Heart", outstation=None, leader_name="Mr T. Dube"),
            "St Anne": Section.objects.create(parish=parish, name="St Anne", outstation=stations["Bvirindi"], leader_name="Mrs R. Chari"),
            "St Peter": Section.objects.create(parish=parish, name="St Peter", outstation=stations["St Luke"], leader_name="Mr L. Nyathi"),
        }
        data = [
            ("Moyo", None, "Sacred Heart", "12 Chiremba Rd, Mutare", [
                ("Tafara", "M", date(1978, 3, 4), "head"), ("Rumbidzai", "F", date(1981, 8, 19), "spouse"),
                ("Tinashe", "M", date(2009, 5, 2), "child"), ("Chenai", "F", date(2014, 11, 23), "child")]),
            ("Chari", "Bvirindi", "St Anne", "Bvirindi Village", [
                ("Edmore", "M", date(1969, 1, 14), "head"), ("Patience", "F", date(1972, 6, 30), "spouse"),
                ("Kudzai", "F", date(2001, 9, 9), "child")]),
            ("Nyathi", "St Luke", "St Peter", "St Luke Township", [
                ("Lovemore", "M", date(1985, 12, 1), "head"), ("Nomsa", "F", date(1988, 4, 17), "spouse"),
                ("Thabo", "M", date(2016, 2, 8), "child")]),
            ("Dube", None, "Sacred Heart", "4 Park Lane, Mutare", [
                ("Thomas", "M", date(1958, 7, 21), "head"), ("Grace", "F", date(1961, 10, 5), "spouse")]),
        ]
        people = {}
        for surname, station, sec, addr, members in data:
            fam = Family.objects.create(parish=parish, name=surname, outstation=stations.get(station), section=secs[sec], address=addr)
            for first, gender, dob, rel in members:
                people[(first, surname)] = Congregant.objects.create(
                    parish=parish, outstation=fam.outstation, section=fam.section, family=fam, first_name=first,
                    last_name=surname, gender=gender, date_of_birth=dob, relationship=rel, address=addr)
        P = people
        for key, (when, place, by) in {
            ("Tafara", "Moyo"): (date(1978, 5, 7), "St Paul's Parish", "Fr J. Banda"),
            ("Rumbidzai", "Moyo"): (date(1981, 10, 11), "St Paul's Parish", "Fr J. Banda"),
            ("Tinashe", "Moyo"): (date(2009, 7, 5), "St Paul's Parish", "Fr M. Moyo"),
            ("Edmore", "Chari"): (date(1969, 3, 2), "Bvirindi", "Fr P. Zinyama"),
            ("Kudzai", "Chari"): (date(2001, 11, 4), "Bvirindi", "Fr M. Moyo"),
            ("Lovemore", "Nyathi"): (date(1985, 12, 29), "St Luke", "Fr P. Zinyama"),
        }.items():
            Baptism.objects.create(parish=parish, congregant=P[key], date=when, place=place, minister=by, godparents="Sponsors on file")
        Confirmation.objects.create(parish=parish, congregant=P[("Tafara", "Moyo")], date=date(1992, 6, 14), place="St Paul's Parish", minister="Bishop D. Chikwanha", confirmation_name="Peter")
        Confirmation.objects.create(parish=parish, congregant=P[("Kudzai", "Chari")], date=date(2016, 5, 22), place="Bvirindi", minister="Bishop D. Chikwanha", confirmation_name="Mary")
        Marriage.objects.create(parish=parish, groom=P[("Tafara", "Moyo")], bride=P[("Rumbidzai", "Moyo")], groom_name="Tafara Moyo", bride_name="Rumbidzai Moyo",
                                date=date(2005, 9, 17), place="St Paul's Parish", minister="Fr J. Banda", witnesses="E. Chari, P. Chari")
