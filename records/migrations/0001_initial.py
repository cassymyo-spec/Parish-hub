import django.core.validators
import django.db.models.deletion
import uuid
import records.models
from django.conf import settings
from django.db import migrations, models

class Migration(migrations.Migration):
    initial = True
    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("core", "0004_deanery"),
    ]
    operations = [
        migrations.CreateModel(
            name="Document",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("title", models.CharField(max_length=200)),
                ("reference_number", models.CharField(blank=True, max_length=80)),
                ("category", models.CharField(choices=[("constitution", "Constitution / Statutes"), ("policy", "Policy / Guideline"), ("circular", "Circular / Notice"), ("correspondence", "Official Correspondence"), ("minutes", "Approved Meeting Minutes"), ("report", "Report"), ("finance", "Financial Document"), ("safeguarding", "Safeguarding / Compliance"), ("other", "Other")], default="other", max_length=20)),
                ("description", models.TextField(blank=True)),
                ("scope_type", models.CharField(choices=[("diocese", "Diocese"), ("deanery", "Deanery"), ("parish", "Parish"), ("outstation", "Outstation")], max_length=12)),
                ("status", models.CharField(choices=[("draft", "Draft"), ("published", "Published"), ("archived", "Archived")], default="draft", max_length=12)),
                ("effective_date", models.DateField(blank=True, null=True)),
                ("review_date", models.DateField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("created_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="created_official_documents", to=settings.AUTH_USER_MODEL)),
                ("deanery", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name="official_documents", to="core.deanery")),
                ("diocese", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name="official_documents", to="core.diocese")),
                ("outstation", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name="official_documents", to="core.outstation")),
                ("parish", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name="official_documents", to="core.parish")),
            ],
            options={"ordering": ["-updated_at", "title"]},
        ),
        migrations.CreateModel(
            name="DocumentVersion",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("version_number", models.PositiveIntegerField()),
                ("file", models.FileField(upload_to=records.models.record_upload_path, validators=[django.core.validators.FileExtensionValidator(["pdf", "doc", "docx", "odt", "xls", "xlsx", "ppt", "pptx", "jpg", "jpeg", "png"])])),
                ("original_filename", models.CharField(max_length=255)),
                ("content_type", models.CharField(blank=True, max_length=120)),
                ("file_size", models.PositiveBigIntegerField(default=0)),
                ("change_summary", models.CharField(blank=True, max_length=500)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("document", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="versions", to="records.document")),
                ("uploaded_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="uploaded_document_versions", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["-version_number"]},
        ),
        migrations.AddConstraint(model_name="document", constraint=models.CheckConstraint(condition=(models.Q(scope_type="diocese", diocese__isnull=False, deanery__isnull=True, parish__isnull=True, outstation__isnull=True) | models.Q(scope_type="deanery", diocese__isnull=True, deanery__isnull=False, parish__isnull=True, outstation__isnull=True) | models.Q(scope_type="parish", diocese__isnull=True, deanery__isnull=True, parish__isnull=False, outstation__isnull=True) | models.Q(scope_type="outstation", diocese__isnull=True, deanery__isnull=True, parish__isnull=True, outstation__isnull=False)), name="document_exactly_one_scope")),
        migrations.AddConstraint(model_name="documentversion", constraint=models.UniqueConstraint(fields=("document", "version_number"), name="unique_document_version_number")),
        migrations.AddIndex(model_name="document", index=models.Index(fields=["scope_type", "status"], name="records_doc_scope_status_idx")),
        migrations.AddIndex(model_name="document", index=models.Index(fields=["category", "updated_at"], name="records_doc_cat_updated_idx")),
    ]
