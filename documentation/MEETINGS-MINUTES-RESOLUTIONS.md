# Meetings, Minutes and Resolutions

## 1. Purpose

The Meetings module extends Parish Hub's organisational hierarchy and Governance module. It provides a traceable workflow for scheduling meetings, preparing agendas, recording attendance, keeping minutes, passing resolutions and tracking follow-up actions.

The module supports the four organisational scopes:

- Diocese
- Deanery
- Parish
- Outstation

A meeting belongs to exactly one scope. Parish and outstation meetings can be managed by users with the relevant parish permissions. Diocese and deanery meetings are visible to users whose hierarchical memberships cover the relevant organisation, but their creation and changes remain restricted to platform administrators under the existing read-only oversight model.

## 2. Main workflow

1. An authorised user schedules a meeting and selects its organisational scope.
2. The organiser adds agenda items and optional presenters.
3. The secretary records each person's attendance as Present, Apology or Absent.
4. The secretary captures the minutes, including opening prayer, proceedings and closing prayer.
5. Decisions are recorded as resolutions with a unique reference within that meeting and an outcome of Passed, Rejected or Deferred.
6. Resolutions can have action items assigned to congregants, with due dates and progress status.
7. The meeting can be marked Completed or Cancelled. Its records remain available for historical reference.

## 3. Data model

### Meeting

Stores title, meeting type, organisational scope, start and end times, venue, description, status and organiser. Scope validation requires exactly one of Diocese, Deanery, Parish or Outstation.

### MeetingAgendaItem

Stores ordered agenda topics, notes and an optional congregant presenter. Agenda order is unique within a meeting.

### MeetingAttendance

Stores a congregant's attendance status and notes. A congregant can only be recorded once per meeting. Model validation checks that the congregant belongs to the meeting's organisational area.

### MeetingMinutes

One current minutes record per meeting. It stores opening prayer, proceedings, closing prayer, preparer, approver metadata and a version number. Approval metadata is reserved for a future approval workflow; this phase does not expose an approve action. Every save also creates an immutable `MeetingMinutesRevision` snapshot, preserving the content and author of earlier versions. Saving an amended draft clears prior approval metadata so amended minutes must be reviewed again.

### Resolution

Stores a reference, title, decision text, proposer and outcome. Resolution references are unique within a meeting.

### ActionItem

Stores the follow-up work, optional related resolution, assignee, due date, status and completion timestamp. The selected resolution must belong to the same meeting, and an assignee must belong to the meeting's organisational scope.

## 4. Permissions

The module introduces four permission codes:

- `meetings.view`
- `meetings.create`
- `meetings.edit`
- `meetings.delete`

The existing central permission service remains authoritative. The default Secretary and Outstation Leader roles receive meeting view/create/edit permissions. The Treasurer and Read only roles receive view access only. Parish Admin and Parish Priest inherit the normal full module access through their existing role definitions.

Hierarchical oversight memberships remain read-only. They can view meetings within their authorised Diocese or Deanery scope but cannot create or change meeting records. Parish-level writers can manage meetings for their active parish and its outstations.

## 5. Tenant isolation

The module applies both application-level scope filtering and PostgreSQL Row-Level Security. Meeting visibility is derived from the authenticated user's accessible parish IDs. Diocese and Deanery meeting visibility is resolved through the hierarchy; parish and outstation visibility is constrained to covered parishes.

Writes require platform-administrator context or a writable active parish context matching the meeting's parish or outstation. Child tables inherit the policy through their parent meeting. This protects agenda items, attendance, minutes, resolutions and action items as well as the meeting itself.

The PostgreSQL runtime role must follow the existing Parish Hub deployment requirements: it must not be a superuser, table owner or have `BYPASSRLS`.

## 6. Application routes

- `/meetings/` — meeting list
- `/meetings/new/` — schedule a meeting
- `/meetings/<uuid>/` — meeting workspace
- `/meetings/<uuid>/agenda/add/` — add agenda item
- `/meetings/<uuid>/attendance/add/` — record attendance
- `/meetings/<uuid>/minutes/` — save minutes
- `/meetings/<uuid>/resolutions/add/` — record resolution
- `/meetings/<uuid>/actions/add/` — add follow-up action
- `/meetings/<uuid>/status/<status>/` — complete or cancel meeting
- `/meetings/actions/<uuid>/status/<status>/` — update action status

All state-changing routes require POST and the relevant permission.

## 7. Audit trail

Meeting creation, minutes updates and resolution/action creation are recorded through the existing activity log service where a parish context exists. The organiser and minutes preparer are also stored directly on their records. Completed and cancelled meetings are retained rather than deleted.

## 8. Deployment

After deploying the source code, run:

```bash
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py migrate
python manage.py test meetings access_control governance
```

The governance migration chain also reconciles the two existing `0002` migration branches before the committee completion migration, preventing a multiple-leaf migration conflict.

The new migrations are:

- `meetings.0001_initial`
- `access_control.0005_meetings_rls`

## 9. Validation still required

The build environment used to prepare this phase did not have Django installed and could not reach the package index. Python syntax and archive integrity can be checked locally, but Django system checks, migration execution and database-backed tests must be run in the target environment before production deployment. PostgreSQL RLS must be exercised using the actual non-owner runtime database role.

## 10. Follow-up enhancements

Potential next increments include minute approval workflow, meeting invitations and reminders, PDF minute packs, voting/quorum capture, file attachments, calendar export and automated overdue-action reminders. These are not represented as completed features in this phase.
