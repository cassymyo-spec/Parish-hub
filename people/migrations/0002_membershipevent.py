import uuid

import django.db.models.deletion
from django.db import migrations, models
from django.utils import timezone


def seed_membership_history(apps, schema_editor):
    Congregant = apps.get_model("people", "Congregant")
    MembershipEvent = apps.get_model("people", "MembershipEvent")
    Parish = apps.get_model("core", "Parish")
    today = timezone.localdate()
    batch = [MembershipEvent(
        parish_id=parish.pk,
        member_name="Membership tracking baseline",
        event_type="status_baseline",
        effective_date=today,
    ) for parish in Parish.objects.all().iterator()]
    for person in Congregant.objects.all().iterator(chunk_size=1000):
        name = f"{person.first_name} {person.last_name}".strip()
        batch.append(MembershipEvent(
            parish_id=person.parish_id,
            congregant_ref=person.pk,
            member_name=name,
            event_type="registered",
            effective_date=timezone.localdate(person.created_at),
            to_outstation_ref=person.outstation_id,
        ))
        # Existing status is known from the migration date onward, but cannot
        # safely be projected backwards to the member's original registration.
        batch.append(MembershipEvent(
            parish_id=person.parish_id,
            congregant_ref=person.pk,
            member_name=name,
            event_type="status_baseline",
            effective_date=today,
            to_status=person.status,
            to_outstation_ref=person.outstation_id,
        ))
        if len(batch) >= 2000:
            MembershipEvent.objects.bulk_create(batch, batch_size=1000)
            batch = []
    if batch:
        MembershipEvent.objects.bulk_create(batch, batch_size=1000)


class Migration(migrations.Migration):
    dependencies = [("people", "0001_initial"), ("core", "0004_deanery")]

    operations = [
        migrations.CreateModel(
            name="MembershipEvent",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("congregant_ref", models.UUIDField(blank=True, null=True)),
                ("member_name", models.CharField(max_length=161)),
                ("event_type", models.CharField(choices=[("registered", "Registered"), ("status_changed", "Status changed"), ("status_baseline", "Tracking baseline"), ("location_changed", "Location changed"), ("removed", "Record removed")], max_length=24)),
                ("effective_date", models.DateField(db_index=True)),
                ("from_status", models.CharField(blank=True, max_length=10)),
                ("to_status", models.CharField(blank=True, max_length=10)),
                ("from_outstation_ref", models.UUIDField(blank=True, null=True)),
                ("parish", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="membership_events", to="core.parish")),
                ("to_outstation_ref", models.UUIDField(blank=True, null=True)),
            ],
            options={"ordering": ["effective_date", "created_at"]},
        ),
        migrations.AddIndex(model_name="membershipevent", index=models.Index(fields=["parish", "effective_date", "event_type"], name="people_memb_parish_date_idx")),
        migrations.AddIndex(model_name="membershipevent", index=models.Index(fields=["congregant_ref", "effective_date"], name="people_memb_ref_date_idx")),
        migrations.RunPython(seed_membership_history, migrations.RunPython.noop),
    ]
