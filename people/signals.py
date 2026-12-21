from django.db.models.signals import post_save, pre_delete, pre_save
from django.dispatch import receiver
from django.utils import timezone

from core.models import Outstation
from .models import Congregant, MembershipEvent


@receiver(pre_save, sender=Congregant)
def capture_membership_previous_state(sender, instance, update_fields=None, **kwargs):
    instance._membership_update_fields = set(update_fields) if update_fields is not None else None
    if not instance.pk:
        instance._membership_previous = None
        return
    instance._membership_previous = sender.objects.filter(pk=instance.pk).values(
        "parish_id", "outstation_id", "status", "first_name", "last_name"
    ).first()


@receiver(post_save, sender=Congregant)
def record_membership_history(sender, instance, created, **kwargs):
    previous = getattr(instance, "_membership_previous", None)
    name = instance.full_name
    today = timezone.localdate()

    if created:
        MembershipEvent.objects.create(
            parish_id=instance.parish_id,
            congregant_ref=instance.pk,
            member_name=name,
            event_type=MembershipEvent.REGISTERED,
            effective_date=timezone.localdate(instance.created_at),
            to_status=instance.status,
            to_outstation_ref=instance.outstation_id,
        )
        return

    if previous is None:
        return

    update_fields = getattr(instance, "_membership_update_fields", None)
    if (update_fields is None or "status" in update_fields) and previous["status"] != instance.status:
        MembershipEvent.objects.create(
            parish_id=instance.parish_id,
            congregant_ref=instance.pk,
            member_name=name,
            event_type=MembershipEvent.STATUS_CHANGED,
            effective_date=today,
            from_status=previous["status"],
            to_status=instance.status,
            from_outstation_ref=previous["outstation_id"],
            to_outstation_ref=instance.outstation_id,
        )

    if (update_fields is None or "outstation" in update_fields or "outstation_id" in update_fields) and previous["outstation_id"] != instance.outstation_id:
        MembershipEvent.objects.create(
            parish_id=instance.parish_id,
            congregant_ref=instance.pk,
            member_name=name,
            event_type=MembershipEvent.LOCATION_CHANGED,
            effective_date=today,
            from_outstation_ref=previous["outstation_id"],
            to_outstation_ref=instance.outstation_id,
        )



@receiver(pre_delete, sender=Congregant)
def record_membership_removal(sender, instance, **kwargs):
    MembershipEvent.objects.create(
        parish_id=instance.parish_id,
        congregant_ref=instance.pk,
        member_name=instance.full_name,
        event_type=MembershipEvent.REMOVED,
        effective_date=timezone.localdate(),
        from_status=instance.status,
        from_outstation_ref=instance.outstation_id,
    )


@receiver(pre_delete, sender=Outstation)
def record_outstation_removal(sender, instance, **kwargs):
    people = Congregant.objects.filter(outstation_id=instance.pk).only(
        "id", "parish_id", "first_name", "last_name"
    )
    batch = []
    for person in people.iterator(chunk_size=500):
        batch.append(MembershipEvent(
            parish_id=person.parish_id,
            congregant_ref=person.pk,
            member_name=f"{person.first_name} {person.last_name}".strip(),
            event_type=MembershipEvent.LOCATION_CHANGED,
            effective_date=timezone.localdate(),
            from_outstation_ref=instance.pk,
            to_outstation_ref=None,
        ))
        if len(batch) >= 500:
            MembershipEvent.objects.bulk_create(batch, batch_size=500)
            batch = []
    if batch:
        MembershipEvent.objects.bulk_create(batch, batch_size=500)
