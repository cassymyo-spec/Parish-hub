# Communication and Notifications

## Purpose

The Communications module provides a controlled way to publish official announcements, circulars, meeting invitations and urgent notices across Parish Hub's organisational hierarchy: Diocese, Deanery, Parish and Outstation.

## Main capabilities

- Draft, edit, schedule, publish and archive announcements.
- Target one exact organisational scope: diocese, deanery, parish or outstation.
- Link an announcement to a meeting or an official document in the Records module.
- Create in-app notifications for active Parish Hub user accounts in the selected audience.
- Track notification delivery, read time, email delivery time and email errors.
- Optionally send email using the configured Django email backend.
- Provide a personal notification inbox and mark-as-read action.
- Publish due scheduled announcements through a management command.

## Audience rules

- Parish announcements target active user accounts with active membership in that parish.
- Outstation announcements target active accounts whose membership is assigned to that outstation or has main-church access in the same parish.
- Deanery announcements target active user accounts in parishes belonging to that deanery and active deanery oversight memberships.
- Diocese announcements target active user accounts in parishes belonging to that diocese and active diocesan oversight memberships.
- The first release delivers to Parish Hub user accounts. It does not send SMS/WhatsApp to every congregant phone number. Those channels require an approved provider, credentials, consent/opt-out handling, delivery callbacks and cost controls.

## Permissions

The module introduces:

- `communications.view`
- `communications.create`
- `communications.edit`
- `communications.delete`

The standard Secretary and Outstation Leader roles can create and manage notices in their permitted parish/outstation area. Treasurer and Read only roles can view notices. Parish administrator and Priest roles inherit the relevant permissions from their standard role templates. Existing built-in system role templates are refreshed after migrations; custom parish roles are not overwritten.

Diocese and Deanery oversight memberships receive view-only access. Creating and publishing notices at those higher scopes remains a platform administrator operation in this release, consistent with the current central access policy.

## Data model

### Announcement

Stores title, body, category, exact scope, optional meeting/document links, status, optional email delivery flag, scheduled time, publication time and creator.

Exactly one scope FK must be set and it must match `scope_type`. Linked meetings and documents must have the same scope and target object.

### Notification

One row per announcement and recipient. It stores in-app delivery time, read time and optional email delivery outcome. A database unique constraint prevents duplicate notifications for the same recipient and announcement.

## Publication lifecycle

1. Draft: saved but not distributed.
2. Scheduled: saved with a future publish time.
3. Published: recipients are snapshotted into notification rows; optional email is attempted.
4. Archived: removed from active communications lists as appropriate, while history remains.

Published announcements are immutable through the normal edit view. Archive is a separate action.

## Scheduled publishing

Run the following command from the project root:

```bash
python manage.py publish_scheduled_announcements
```

For automatic scheduling, configure cron or an existing task scheduler to run it every few minutes. Example cron entry (adjust the project and virtual-environment paths):

```cron
*/5 * * * * cd /path/to/Parish-hub && /path/to/venv/bin/python manage.py publish_scheduled_announcements
```

The command is idempotent: already published announcements are skipped.

## Email configuration

Email uses the existing `DEFAULT_FROM_EMAIL` and configured `EMAIL_*` settings / `core.mail.ConfiguredEmailBackend`. Test mail delivery in staging before enabling `send_email` for production announcements. Email failure is recorded per recipient and does not roll back the in-app notification.

## Security and tenant isolation

- All application views require authentication and central permission checks.
- Announcement querysets are filtered by accessible organisational scope and per-parish permission codes.
- Non-superusers can create notices only at their own parish/outstation scope and within their assigned outstation boundary.
- Exact scope validation is repeated in the model.
- Meeting/document links are checked against the announcement's exact scope.
- Notification inbox rows are filtered to the signed-in recipient.
- PostgreSQL RLS is enabled for announcements and notifications. The runtime database role must not be a superuser, table owner or have `BYPASSRLS`.
- Use a separate migration/table-owner database role. Run migrations using the deployment's established migration process.

## Routes

- `/communications/` — announcement list
- `/communications/new/` — create announcement
- `/communications/<uuid>/` — announcement detail
- `/communications/<uuid>/edit/` — edit draft/scheduled announcement
- `/communications/<uuid>/publish/` — publish now
- `/communications/<uuid>/archive/` — archive
- `/inbox/` — personal notification inbox
- `/inbox/<uuid>/read/` — mark notification as read

## Deployment and validation

```bash
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py migrate
python manage.py test communications access_control
python manage.py publish_scheduled_announcements
```

Configure SMTP before enabling email. Configure cron for scheduled publication. Verify the PostgreSQL RLS policies with the actual non-owner runtime role and test users from different parishes, deaneries and dioceses.

## Known limitations and next integrations

- SMS and WhatsApp delivery are not implemented in this release.
- Congregants without Parish Hub user accounts do not receive in-app or email notices through this module.
- Scheduled delivery depends on the management command being run by cron or a task scheduler.
- Delivery tracking for email reflects the SMTP backend's send result, not proof that the recipient opened or read the email.
- Future work: SMS gateway integration, WhatsApp Business API integration, subscriber preferences, consent and opt-out management, retry queues, delivery webhooks, message templates and bulk-send rate limits.
