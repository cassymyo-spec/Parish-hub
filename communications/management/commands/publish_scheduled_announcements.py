from django.core.management.base import BaseCommand
from django.utils import timezone
from django.db import connection, transaction
from communications.models import Announcement
from communications.views import _publish

class Command(BaseCommand):
    help = "Publish communications whose scheduled time has arrived. Run from cron or a task scheduler."
    def handle(self, *args, **options):
        count = 0
        # This trusted scheduled worker must read across tenants. It runs as a
        # service process, not in a user request, so explicitly establish the
        # platform context for the duration of this transaction on PostgreSQL.
        with transaction.atomic():
            if connection.vendor == "postgresql":
                with connection.cursor() as cursor:
                    cursor.execute("SELECT set_config('parish_hub.is_platform_admin', '1', true)")
            due = Announcement.objects.filter(status=Announcement.SCHEDULED, publish_at__lte=timezone.now()).order_by("publish_at")
            for item in due.iterator():
                _publish(item)
                count += 1
        self.stdout.write(self.style.SUCCESS(f"Published {count} scheduled announcement(s)."))
