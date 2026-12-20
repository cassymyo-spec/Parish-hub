import shutil
import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings

from accounts.models import User
from core.models import Parish
from people.models import Congregant

from .models import Baptism, Confirmation, Marriage


class SacramentCertificateTests(TestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.media_root = tempfile.mkdtemp()
        cls.media_override = override_settings(MEDIA_ROOT=cls.media_root)
        cls.media_override.enable()

    @classmethod
    def tearDownClass(cls):
        cls.media_override.disable()
        shutil.rmtree(cls.media_root, ignore_errors=True)
        super().tearDownClass()

    def setUp(self):
        self.parish = Parish.objects.create(name="St Test")
        self.user = User.objects.create_superuser(
            email="tester@example.test", password="Parish2026!", first_name="Test", last_name="User",
            parish=self.parish,
        )
        self.client.force_login(self.user)
        self.groom = Congregant.objects.create(parish=self.parish, first_name="Tendai", last_name="Moyo", gender="M")
        self.bride = Congregant.objects.create(parish=self.parish, first_name="Rudo", last_name="Ncube", gender="F")
        self.person = Congregant.objects.create(parish=self.parish, first_name="Tariro", last_name="Zhou", gender="F")

    def post_form(self, url, data):
        return self.client.post(url, data, HTTP_HX_REQUEST="true", HTTP_HOST="localhost")

    def test_lookup_returns_matching_scoped_people(self):
        response = self.client.get("/congregants/lookup/?scope=groom&q=tendai", HTTP_HOST="localhost")
        self.assertEqual(response.status_code, 200)
        results = response.json()["results"]
        self.assertEqual(len(results), 1)
        self.assertIn("Tendai Moyo", results[0]["label"])
        self.assertEqual(results[0]["name"], "Tendai Moyo")
        self.assertEqual(results[0]["initials"], "TM")
        self.assertEqual(results[0]["meta"], "Main church")

        response = self.client.get("/congregants/lookup/?scope=bride&q=tendai", HTTP_HOST="localhost")
        self.assertEqual(response.json()["results"], [])

    def test_marriage_upload_image_and_view_file(self):
        response = self.post_form("/marriages/new/", {
            "groom": self.groom.pk,
            "bride": self.bride.pk,
            "date": "2026-01-02",
            "place": "St Test",
            "minister": "Fr Test",
            "certificate_file": SimpleUploadedFile("scan.jpg", b"fake-jpeg", content_type="image/jpeg"),
        })
        self.assertEqual(response.status_code, 204)
        marriage = Marriage.objects.get()
        self.assertEqual(marriage.groom_name, "Tendai Moyo")
        self.assertEqual(marriage.bride_name, "Rudo Ncube")
        self.assertTrue(marriage.certificate_file.name.endswith(".jpg"))

        file_response = self.client.get(f"/certificates/marriage/{marriage.pk}/file/", HTTP_HOST="localhost")
        self.assertEqual(file_response.status_code, 200)
        self.assertEqual(file_response["Content-Type"], "image/jpeg")
        self.assertEqual(b"".join(file_response.streaming_content), b"fake-jpeg")

        edit = self.client.get(f"/marriages/{marriage.pk}/edit/", HTTP_HX_REQUEST="true", HTTP_HOST="localhost")
        self.assertContains(edit, "Tendai Moyo")
        self.assertContains(edit, "Rudo Ncube")
        self.assertContains(edit, "View certificate")
        self.assertContains(edit, "Congregants register")
        self.assertContains(edit, "lookup-avatar")
        self.assertContains(edit, "Main church")

    def test_marriage_without_certificate_is_allowed(self):
        response = self.post_form("/marriages/new/", {
            "groom_name": "Outside Groom",
            "bride_name": "Outside Bride",
            "date": "2026-02-03",
            "place": "St Test",
            "minister": "Fr Test",
        })
        self.assertEqual(response.status_code, 204)
        marriage = Marriage.objects.get()
        self.assertFalse(marriage.certificate_file)

    def test_baptism_and_confirmation_accept_pdf_upload(self):
        response = self.post_form("/baptisms/new/", {
            "congregant": self.person.pk,
            "date": "2026-03-01",
            "place": "St Test",
            "minister": "Fr Test",
            "certificate_file": SimpleUploadedFile("baptism.pdf", b"%PDF-1.4", content_type="application/pdf"),
        })
        self.assertEqual(response.status_code, 204)
        baptism = Baptism.objects.get()
        self.assertTrue(baptism.certificate_file.name.endswith(".pdf"))
        file_response = self.client.get(f"/certificates/baptism/{baptism.pk}/file/", HTTP_HOST="localhost")
        self.assertEqual(file_response["Content-Type"], "application/pdf")

        response = self.post_form("/confirmations/new/", {
            "congregant": self.person.pk,
            "date": "2026-04-01",
            "place": "St Test",
            "minister": "Fr Test",
            "certificate_file": SimpleUploadedFile("confirmation.png", b"fake-png", content_type="image/png"),
        })
        self.assertEqual(response.status_code, 204)
        confirmation = Confirmation.objects.get()
        self.assertTrue(confirmation.certificate_file.name.endswith(".png"))

    def test_certificate_rejects_unsupported_file_type(self):
        response = self.post_form("/marriages/new/", {
            "groom": self.groom.pk,
            "bride": self.bride.pk,
            "date": "2026-01-02",
            "place": "St Test",
            "minister": "Fr Test",
            "certificate_file": SimpleUploadedFile("scan.exe", b"nope", content_type="application/octet-stream"),
        })
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Marriage.objects.exists())
