# Parish Hub — Document and Records Management

## 1. Purpose

The Document and Records Management module provides a controlled register for official church documents across the Diocese → Deanery → Parish → Outstation hierarchy. It is intended for constitutions and statutes, policies, circulars, official correspondence, approved meeting minutes, reports, financial documents, safeguarding and compliance records, and other institutional material.

The module is a document register with versioned file storage. It does not replace the Meetings module's minutes and resolutions workflow; approved minutes can be registered here as a durable institutional record.

## 2. Organisational scope

Every document belongs to exactly one organisational scope:

- Diocese
- Deanery
- Parish
- Outstation

The database check constraint and model validation require exactly one matching scope foreign key. Parish and outstation documents are manageable by appropriately permitted parish users. Diocesan and deanery documents can be registered and managed by a platform administrator in this implementation. Hierarchical oversight users can view records in the scopes covered by their membership and `records.view` permission.

## 3. Document metadata

Each `Document` stores:

- Title and optional reference number.
- Category and description.
- Organisational scope.
- Status: draft, published or archived.
- Effective date and optional review date.
- Creator and timestamps.

The review date cannot be earlier than the effective date. Archiving preserves the register entry and all existing file versions. Archived records cannot receive additional versions.

## 4. Categories

The initial categories are Constitution / Statutes, Policy / Guideline, Circular / Notice, Official Correspondence, Approved Meeting Minutes, Report, Financial Document, Safeguarding / Compliance and Other. These are controlled categories rather than user-entered free text, which keeps reporting consistent.

## 5. File versions

Each `DocumentVersion` is an immutable upload associated with a document. Version numbers are sequential within a document and protected by a unique database constraint. A correction or replacement is uploaded as a new version; the previous file is retained. Each version records the original filename, content type, size, change summary, uploader and timestamp.

Allowed extensions: PDF, DOC, DOCX, ODT, XLS, XLSX, PPT, PPTX, JPG, JPEG and PNG. Maximum upload size: 20 MB. Extension validation is not a substitute for malware scanning or content inspection. Production deployments should add antivirus scanning and consider rejecting files whose detected MIME type does not match their extension.

## 6. Permissions

The module adds these centralized permission codes:

- `records.view`
- `records.create`
- `records.edit`
- `records.delete` (reserved for a future controlled deletion workflow)

Default role guidance:

- Parish Admin and Parish Priest: full records permissions through their existing broad role grants.
- Secretary: view, create and edit.
- Treasurer: view.
- Outstation Leader: view, create and edit within their assigned outstation scope.
- Read only: view.

An organizational oversight membership can grant only read-only permissions. A person holding a leadership title does not automatically receive software permissions; role assignment remains separate from governance appointments.

## 7. Security and tenant isolation

Application queries are scoped through the centralized access-control policies and accessible parish membership. A user must have `records.view` to list, inspect or download a document. Upload, publish and archive operations additionally require the relevant create/edit permission and a manageable parish/outstation scope. Non-superusers cannot create diocesan or deanery records through the form.

PostgreSQL RLS is added for `records_document` and `records_documentversion`. Document rows use the same hierarchy-aware read scope as meetings. Writes require platform-admin context or an active writable parish context. Version rows inherit access from their parent document.

Downloads are served through an authenticated view, not a public media URL. Production web-server configuration must deny direct public access to `MEDIA_ROOT/private_records/`; otherwise a guessed or leaked storage URL could bypass application authorization. Keep media storage private and back it up securely.

## 8. Application routes

- `/documents/` — searchable document register.
- `/documents/new/` — create a document register entry.
- `/documents/<uuid>/` — document details and version history.
- `/documents/<uuid>/versions/` — upload a new version.
- `/documents/versions/<uuid>/download/` — permission-checked file download.
- `/documents/<uuid>/publish/` — publish a draft record.
- `/documents/<uuid>/archive/` — archive a record while retaining its history.

Publishing and archiving are POST-only operations protected by CSRF middleware.

## 9. Audit and retention

Create, upload, publish and archive actions are written to the existing activity log. Existing versions are retained when a document is archived. There is intentionally no normal-user hard-delete workflow. A formal retention schedule, legal hold, disposal approval and secure deletion process should be agreed with the church before implementing deletion or automatic retention expiry.

## 10. Deployment

Install dependencies and apply migrations:

```bash
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py migrate
python manage.py test records access_control governance meetings
```

Set a durable, private `MEDIA_ROOT` with adequate disk capacity. Ensure the application process can write to it, backups include it, and the reverse proxy does not serve `private_records` directly. For object storage, use private buckets and short-lived signed URLs only after the same permission check.

## 11. Validation and remaining work

The implementation includes model tests for exact organisational scope, hierarchy-level registration, review-date validation and immutable version uploads. The project should also be tested against PostgreSQL using the real non-owner runtime database role; RLS migrations must be exercised in that environment. Django runtime tests and PostgreSQL migrations must not be considered passed until executed there.

Recommended follow-up improvements:

1. Malware scanning and MIME/content verification on upload.
2. Document approval workflow with named reviewers and approval history.
3. Retention schedules, legal holds and disposal authorisation.
4. Full-text search and OCR for scanned documents.
5. Linking approved minutes and resolutions directly to their meeting records.
6. Notifications for upcoming review dates and newly published circulars.
7. Optional private object storage for larger deployments.
