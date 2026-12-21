from datetime import date
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from core.models import Diocese, Deanery, Parish, Outstation
from .models import Document, DocumentVersion


class DocumentRecordTests(TestCase):
    def setUp(self):
        self.diocese = Diocese.objects.create(name="Records Diocese")
        self.deanery = Deanery.objects.create(diocese=self.diocese, name="Records Deanery")
        self.parish = Parish.objects.create(name="Records Parish", deanery=self.deanery)
        self.station = Outstation.objects.create(parish=self.parish, name="Records Outstation")

    def test_document_requires_exactly_one_matching_scope(self):
        document = Document(title="Constitution", scope_type=Document.PARISH, parish=self.parish, diocese=self.diocese)
        with self.assertRaises(ValidationError):
            document.save()

    def test_document_can_be_registered_at_each_hierarchy_level(self):
        examples = [
            Document(title="Diocesan circular", scope_type=Document.DIOCESE, diocese=self.diocese),
            Document(title="Deanery circular", scope_type=Document.DEANERY, deanery=self.deanery),
            Document(title="Parish policy", scope_type=Document.PARISH, parish=self.parish),
            Document(title="Outstation notice", scope_type=Document.OUTSTATION, outstation=self.station),
        ]
        for item in examples:
            item.save()
        self.assertEqual(Document.objects.count(), 4)

    def test_review_date_cannot_precede_effective_date(self):
        document = Document(title="Policy", scope_type=Document.PARISH, parish=self.parish,
                            effective_date=date(2026, 5, 1), review_date=date(2026, 4, 1))
        with self.assertRaises(ValidationError):
            document.save()

    @override_settings(MEDIA_ROOT="/tmp/parish-hub-records-tests")
    def test_document_versions_are_sequential_and_immutable(self):
        document = Document.objects.create(title="Parish policy", scope_type=Document.PARISH, parish=self.parish)
        version = DocumentVersion.objects.create(
            document=document, version_number=1,
            file=SimpleUploadedFile("policy.pdf", b"%PDF-1.4 test", content_type="application/pdf"),
        )
        self.assertEqual(version.version_number, 1)
        version.change_summary = "Attempted overwrite"
        with self.assertRaises(ValidationError):
            version.save()
