"""
API tests for the agreement app: submission, ownership-scoped listings,
admin review with status filter, summary-PDF generation, audit trail and
email notifications.
"""
import io

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core import mail
from django.test import TestCase
from PIL import Image
from reportlab.pdfgen import canvas as pdf_canvas

from rest_framework.test import APIClient

from datetime import timedelta
from django.utils import timezone
from accounts.models import UserAccounts
from .models import Agreement, AuditLog, NationalIDOTP, Pdf_agreement

AGREEMENT_URL = '/api/agreement/'
MY_AGREEMENTS_URL = '/api/my-agreements/'
AGREEMENT_LIST_URL = '/api/agreement_list/'
AUDIT_LOG_URL = '/api/audit-log/'
SEND_OTP_URL = '/api/national-id/send-otp/'
VERIFY_OTP_URL = '/api/national-id/verify-otp/'
TEST_NATIONAL_ID = '1234567890123456'

PNG_1X1 = None
SMALL_PDF = None


def mark_national_id_verified(user, national_id=TEST_NATIONAL_ID):
    return NationalIDOTP.objects.create(
        user=user,
        national_id=national_id,
        email=user.email,
        otp_hash='0' * 64,
        expires_at=timezone.now() + timedelta(minutes=10),
        verified_at=timezone.now(),
        consumed=False,
    )


def make_png():
    """A small valid PNG produced with PIL (passes the image validator)."""
    global PNG_1X1
    if PNG_1X1 is None:
        buffer = io.BytesIO()
        Image.new('RGB', (4, 4), color=(46, 204, 113)).save(buffer, format='PNG')
        PNG_1X1 = buffer.getvalue()
    return PNG_1X1


def make_pdf():
    """A tiny valid PDF produced with ReportLab (passes the PDF validator)."""
    global SMALL_PDF
    if SMALL_PDF is None:
        buffer = io.BytesIO()
        page = pdf_canvas.Canvas(buffer)
        page.drawString(100, 750, 'Test agreement template')
        page.save()
        SMALL_PDF = buffer.getvalue()
    return SMALL_PDF


def image_file(name='photo.png'):
    return SimpleUploadedFile(name, make_png(), content_type='image/png')


def pdf_file(name='template.pdf'):
    return SimpleUploadedFile(name, make_pdf(), content_type='application/pdf')


def base_agreement_payload(pdf_agreement_id, **overrides):
    payload = {
        'pdf_agreement': pdf_agreement_id,
        'your_name': 'John Doe',
        'father_name': 'Michael Doe',
        'grand_father_name': 'Robert Doe',
        'gender': 'M',
        'address': 'Bole Road #12',
        'city': 'Addis Ababa',
        'nationality': 'Ethiopian',
        'phone_number': '+251911234567',
        'email_account': 'john@example.com',
        'national_id': TEST_NATIONAL_ID,
        'profile_photo': image_file('profile.png'),
        'signature': image_file('signature.png'),
    }
    payload.update(overrides)
    return payload


class AgreementTestBase(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = UserAccounts.objects.create_user(
            username='signer', email='signer@example.com',
            password='StrongPass!123', phone_number='+251911234567',
        )
        self.other_user = UserAccounts.objects.create_user(
            username='other', email='other@example.com',
            password='StrongPass!123', phone_number='+251911234568',
        )
        self.staff = UserAccounts.objects.create_user(
            username='reviewer', email='reviewer@example.com',
            password='StrongPass!123', phone_number='+251911234569',
            is_staff=True,
        )
        self.template = Pdf_agreement.objects.create(
            type_of_agreement='Rental Agreement',
            pdf_file=pdf_file('rental.pdf'),
        )


class AgreementCreateAPITest(AgreementTestBase):
    def test_submit_agreement_success(self):
        self.client.force_authenticate(user=self.user)
        mark_national_id_verified(self.user)
        response = self.client.post(
            AGREEMENT_URL, base_agreement_payload(self.template.id), format='multipart'
        )
        self.assertEqual(response.status_code, 201)
        agreement = Agreement.objects.get(pk=response.data['id'])
        self.assertEqual(agreement.user, self.user)
        self.assertEqual(agreement.status, 'pending')
        self.assertEqual(agreement.pdf_agreement_name, 'Rental Agreement')
        self.assertEqual(agreement.national_id, TEST_NATIONAL_ID)
        self.assertTrue(agreement.national_id_verified)

    def test_submission_writes_audit_log_and_sends_confirmation_email(self):
        self.client.force_authenticate(user=self.user)
        mark_national_id_verified(self.user)
        self.client.post(
            AGREEMENT_URL, base_agreement_payload(self.template.id), format='multipart'
        )
        self.assertTrue(
            AuditLog.objects.filter(action='created', agreement_name__icontains='John').exists()
        )
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('john@example.com', mail.outbox[0].to)

    def test_missing_signature_rejected(self):
        self.client.force_authenticate(user=self.user)
        payload = base_agreement_payload(self.template.id)
        payload.pop('signature')
        response = self.client.post(AGREEMENT_URL, payload, format='multipart')
        self.assertEqual(response.status_code, 400)

    def test_invalid_name_rejected(self):
        self.client.force_authenticate(user=self.user)
        payload = base_agreement_payload(self.template.id, your_name='J0hn 123')
        response = self.client.post(AGREEMENT_URL, payload, format='multipart')
        self.assertEqual(response.status_code, 400)

    def test_authentication_required(self):
        response = self.client.post(
            AGREEMENT_URL, base_agreement_payload(self.template.id), format='multipart'
        )
        self.assertEqual(response.status_code, 401)


class MyAgreementsAPITest(AgreementTestBase):
    def test_returns_only_own_agreements(self):
        Agreement.objects.create(
            user=self.user, pdf_agreement=self.template,
            pdf_agreement_name='Rental Agreement', your_name='John Doe',
            father_name='a', grand_father_name='a', address='x', city='Addis Ababa',
            nationality='Ethiopian', phone_number='+251911234567',
            profile_photo=image_file(), photo_of_userID=image_file(),
            signature=image_file(),
        )
        Agreement.objects.create(
            user=self.other_user, pdf_agreement=self.template,
            pdf_agreement_name='Rental Agreement', your_name='Other Person',
            father_name='a', grand_father_name='a', address='x', city='Addis Ababa',
            nationality='Ethiopian', phone_number='+251911234568',
            profile_photo=image_file(), photo_of_userID=image_file(),
            signature=image_file(),
        )
        self.client.force_authenticate(user=self.user)
        response = self.client.get(MY_AGREEMENTS_URL)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]['your_name'], 'John Doe')

    def test_requires_authentication(self):
        response = self.client.get(MY_AGREEMENTS_URL)
        self.assertEqual(response.status_code, 401)


class AgreementListAdminAPITest(AgreementTestBase):
    def _create(self, user, name, status='pending'):
        return Agreement.objects.create(
            user=user, pdf_agreement=self.template,
            pdf_agreement_name='Rental Agreement', your_name=name,
            father_name='a', grand_father_name='a', address='x', city='Addis Ababa',
            nationality='Ethiopian', phone_number='+251911234567', status=status,
            profile_photo=image_file(), photo_of_userID=image_file(),
            signature=image_file(),
        )

    def test_forbidden_for_regular_user(self):
        self.client.force_authenticate(user=self.user)
        response = self.client.get(AGREEMENT_LIST_URL)
        self.assertEqual(response.status_code, 403)

    def test_admin_sees_all_with_status_filter(self):
        self._create(self.user, 'Alpha Person', status='pending')
        self._create(self.other_user, 'Beta Person', status='approved')
        self.client.force_authenticate(user=self.staff)

        all_response = self.client.get(AGREEMENT_LIST_URL)
        self.assertEqual(all_response.status_code, 200)
        self.assertEqual(all_response.data['count'], 2)
        self.assertEqual(len(all_response.data['results']), 2)

        pending_response = self.client.get(AGREEMENT_LIST_URL, {'status': 'pending'})
        self.assertEqual(len(pending_response.data['results']), 1)
        self.assertEqual(pending_response.data['results'][0]['status'], 'pending')

    def test_admin_search_by_name(self):
        self._create(self.user, 'Alpha Person')
        self._create(self.other_user, 'Beta Person')
        self.client.force_authenticate(user=self.staff)
        response = self.client.get(AGREEMENT_LIST_URL, {'search': 'beta'})
        self.assertEqual(len(response.data['results']), 1)
        self.assertEqual(response.data['results'][0]['your_name'], 'Beta Person')

    def test_admin_pagination_respects_page_size(self):
        self._create(self.user, 'First Person')
        self._create(self.other_user, 'Second Person')
        self.client.force_authenticate(user=self.staff)
        response = self.client.get(AGREEMENT_LIST_URL, {'page_size': 1})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['count'], 2)
        self.assertEqual(len(response.data['results']), 1)
        self.assertIsNotNone(response.data['next'])


class AgreementReviewAPITest(AgreementTestBase):
    def setUp(self):
        super().setUp()
        self.agreement = Agreement.objects.create(
            user=self.user, pdf_agreement=self.template,
            pdf_agreement_name='Rental Agreement', your_name='John Doe',
            father_name='a', grand_father_name='a', address='x', city='Addis Ababa',
            nationality='Ethiopian', phone_number='+251911234567',
            email_account='john@example.com',
            profile_photo=image_file(), photo_of_userID=image_file(),
            signature=image_file(),
        )
        # Creating the agreement triggers the "received" confirmation email;
        # clear the outbox so status-change tests assert on their own email.
        mail.outbox.clear()

    def test_admin_can_change_status_and_email_is_sent(self):
        self.client.force_authenticate(user=self.staff)
        response = self.client.patch(
            f'/api/agreement/{self.agreement.id}/', {'status': 'approved'}, format='json'
        )
        self.assertEqual(response.status_code, 200)
        self.agreement.refresh_from_db()
        self.assertEqual(self.agreement.status, 'approved')

        # Status-change email + audit entry
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('approved', mail.outbox[0].subject.lower())
        self.assertTrue(
            AuditLog.objects.filter(
                action='status_changed', agreement_id=self.agreement.id
            ).exists()
        )

    def test_regular_user_cannot_review(self):
        self.client.force_authenticate(user=self.user)
        response = self.client.patch(
            f'/api/agreement/{self.agreement.id}/', {'status': 'approved'}, format='json'
        )
        self.assertEqual(response.status_code, 403)

    def test_admin_can_delete_agreement_and_audit_log_records_it(self):
        self.client.force_authenticate(user=self.staff)
        response = self.client.delete(f'/api/agreement/{self.agreement.id}/')
        self.assertEqual(response.status_code, 204)
        self.assertFalse(Agreement.objects.filter(pk=self.agreement.id).exists())
        self.assertTrue(
            AuditLog.objects.filter(action='deleted', agreement_id=self.agreement.id).exists()
        )

    def test_detail_404_for_unknown_id(self):
        self.client.force_authenticate(user=self.staff)
        response = self.client.get('/api/agreement/999999/')
        self.assertEqual(response.status_code, 404)


class AgreementPDFDownloadAPITest(AgreementTestBase):
    def setUp(self):
        super().setUp()
        self.agreement = Agreement.objects.create(
            user=self.user, pdf_agreement=self.template,
            pdf_agreement_name='Rental Agreement', your_name='John Doe',
            father_name='a', grand_father_name='a', address='x', city='Addis Ababa',
            nationality='Ethiopian', phone_number='+251911234567',
            profile_photo=image_file(), photo_of_userID=image_file(),
            signature=image_file(),
        )

    def test_owner_can_download_summary_pdf(self):
        self.client.force_authenticate(user=self.user)
        response = self.client.get(f'/api/agreement/{self.agreement.id}/pdf/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'application/pdf')
        content = b''.join(response.streaming_content)
        self.assertTrue(content.startswith(b'%PDF'))
        # PDF generation is recorded in the audit trail
        self.assertTrue(
            AuditLog.objects.filter(
                action='pdf_generated', agreement_id=self.agreement.id
            ).exists()
        )

    def test_other_user_forbidden(self):
        self.client.force_authenticate(user=self.other_user)
        response = self.client.get(f'/api/agreement/{self.agreement.id}/pdf/')
        self.assertEqual(response.status_code, 403)

    def test_admin_allowed(self):
        self.client.force_authenticate(user=self.staff)
        response = self.client.get(f'/api/agreement/{self.agreement.id}/pdf/')
        self.assertEqual(response.status_code, 200)

    def test_anonymous_unauthorized(self):
        response = self.client.get(f'/api/agreement/{self.agreement.id}/pdf/')
        self.assertEqual(response.status_code, 401)


class AuditLogAPITest(AgreementTestBase):
    def test_forbidden_for_regular_user(self):
        self.client.force_authenticate(user=self.user)
        response = self.client.get(AUDIT_LOG_URL)
        self.assertEqual(response.status_code, 403)

    def test_admin_can_read_audit_trail(self):
        Agreement.objects.create(
            user=self.user, pdf_agreement=self.template,
            pdf_agreement_name='Rental Agreement', your_name='John Doe',
            father_name='a', grand_father_name='a', address='x', city='Addis Ababa',
            nationality='Ethiopian', phone_number='+251911234567',
            profile_photo=image_file(), photo_of_userID=image_file(),
            signature=image_file(),
        )
        self.client.force_authenticate(user=self.staff)
        response = self.client.get(AUDIT_LOG_URL)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(any(entry['action'] == 'created' for entry in response.data['results']))


class PdfTemplateAPITest(AgreementTestBase):
    def test_admin_can_create_template(self):
        self.client.force_authenticate(user=self.staff)
        payload = {'type_of_agreement': 'Employment Contract', 'pdf_file': pdf_file('emp.pdf')}
        response = self.client.post('/api/pdf_agreement/create/', payload, format='multipart')
        self.assertEqual(response.status_code, 201)
        self.assertTrue(Pdf_agreement.objects.filter(type_of_agreement='Employment Contract').exists())

    def test_non_pdf_upload_rejected(self):
        self.client.force_authenticate(user=self.staff)
        payload = {
            'type_of_agreement': 'Employment Contract',
            'pdf_file': SimpleUploadedFile('fake.pdf', make_png(), content_type='image/png'),
        }
        response = self.client.post('/api/pdf_agreement/create/', payload, format='multipart')
        self.assertEqual(response.status_code, 400)

    def test_template_list_is_public(self):
        response = self.client.get('/api/pdf_agreement/')
        self.assertEqual(response.status_code, 200)

    def test_regular_user_cannot_create_template(self):
        self.client.force_authenticate(user=self.user)
        payload = {'type_of_agreement': 'Employment Contract', 'pdf_file': pdf_file('emp.pdf')}
        response = self.client.post('/api/pdf_agreement/create/', payload, format='multipart')
        self.assertEqual(response.status_code, 403)


class PdfFileServeAPITest(AgreementTestBase):
    def test_sample_endpoint_serves_bundled_pdf(self):
        response = self.client.get('/api/pdf/sample/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'application/pdf')
        self.assertIn('sample_rental_agreement.pdf', response['Content-Disposition'])
        self.assertIn(b'%PDF', b''.join(response.streaming_content))

    def test_serves_bundled_sample_when_no_file_attached(self):
        template = Pdf_agreement.objects.create(type_of_agreement='Rental Agreement (UI Demo)')
        response = self.client.get(f'/api/pdf/{template.pk}/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'application/pdf')
        self.assertIn('sample_rental_agreement.pdf', response['Content-Disposition'])
        self.assertIn(b'%PDF', b''.join(response.streaming_content))

    def test_serves_uploaded_template_file(self):
        response = self.client.get(f'/api/pdf/{self.template.pk}/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'application/pdf')
        self.assertNotIn('sample_rental_agreement.pdf', response.get('Content-Disposition', ''))
        self.assertIn(b'%PDF', b''.join(response.streaming_content))

    def test_unknown_template_404(self):
        response = self.client.get('/api/pdf/99999/')
        self.assertEqual(response.status_code, 404)


class AgreementFileAPITest(AgreementTestBase):
    def setUp(self):
        super().setUp()
        self.agreement = Agreement.objects.create(
            user=self.user, pdf_agreement=self.template,
            pdf_agreement_name='Rental Agreement', your_name='John Doe',
            father_name='Michael', grand_father_name='Robert', address='Bole Road',
            city='Addis Ababa', nationality='Ethiopian', phone_number='+251911234567',
            profile_photo=image_file('profile.png'),
            photo_of_userID=image_file('userid.png'),
            signature=image_file('signature.png'),
        )

    def test_owner_can_fetch_uploaded_files(self):
        self.client.force_authenticate(user=self.user)
        for field_name in ('profile_photo', 'photo_of_userID', 'signature'):
            response = self.client.get(f'/api/agreement/{self.agreement.id}/file/{field_name}/')
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response['X-Content-Type-Options'], 'nosniff')
            self.assertTrue(b''.join(response.streaming_content))

    def test_admin_can_fetch_uploaded_files(self):
        self.client.force_authenticate(user=self.staff)
        response = self.client.get(f'/api/agreement/{self.agreement.id}/file/signature/')
        self.assertEqual(response.status_code, 200)

    def test_other_user_forbidden(self):
        self.client.force_authenticate(user=self.other_user)
        response = self.client.get(f'/api/agreement/{self.agreement.id}/file/photo_of_userID/')
        self.assertEqual(response.status_code, 403)

    def test_anonymous_unauthorized(self):
        response = self.client.get(f'/api/agreement/{self.agreement.id}/file/profile_photo/')
        self.assertEqual(response.status_code, 401)

    def test_invalid_field_returns_404(self):
        self.client.force_authenticate(user=self.staff)
        response = self.client.get(f'/api/agreement/{self.agreement.id}/file/email_account/')
        self.assertEqual(response.status_code, 404)

    def test_serializer_returns_protected_urls(self):
        self.client.force_authenticate(user=self.staff)
        response = self.client.get(f'/api/agreement/{self.agreement.id}/')
        self.assertEqual(response.status_code, 200)
        for field_name in ('profile_photo', 'photo_of_userID', 'signature'):
            self.assertIn(
                f'/api/agreement/{self.agreement.id}/file/{field_name}/',
                response.data[field_name],
            )


class AuditActorAPITest(AgreementTestBase):
    def test_create_status_change_and_delete_record_real_actor(self):
        # Create by signer
        self.client.force_authenticate(user=self.user)
        mark_national_id_verified(self.user)
        create_res = self.client.post(
            AGREEMENT_URL, base_agreement_payload(self.template.id), format='multipart'
        )
        self.assertEqual(create_res.status_code, 201)
        agreement_id = create_res.data['id']
        created_log = AuditLog.objects.filter(
            agreement_id=agreement_id, action='created'
        ).first()
        self.assertIsNotNone(created_log)
        self.assertEqual(created_log.actor, self.user)
        self.assertEqual(created_log.actor_name, self.user.username)

        # Status change by staff reviewer
        self.client.force_authenticate(user=self.staff)
        patch_res = self.client.patch(
            f'/api/agreement/{agreement_id}/', {'status': 'approved'}, format='json'
        )
        self.assertEqual(patch_res.status_code, 200)
        status_log = AuditLog.objects.filter(
            agreement_id=agreement_id, action='status_changed'
        ).first()
        self.assertIsNotNone(status_log)
        self.assertEqual(status_log.actor, self.staff)
        self.assertEqual(status_log.actor_name, self.staff.username)

        # Delete by staff reviewer
        delete_res = self.client.delete(f'/api/agreement/{agreement_id}/')
        self.assertEqual(delete_res.status_code, 204)
        delete_log = AuditLog.objects.filter(
            agreement_id=agreement_id, action='deleted'
        ).first()
        self.assertIsNotNone(delete_log)
        self.assertEqual(delete_log.actor, self.staff)
        self.assertEqual(delete_log.actor_name, self.staff.username)


class AgreementVerificationAPITest(AgreementTestBase):
    def test_submission_generates_hash_code_and_captures_metadata(self):
        self.client.force_authenticate(user=self.user)
        mark_national_id_verified(self.user)
        payload = base_agreement_payload(
            self.template.id,
            document_hash='0' * 64,
            submitted_ip='1.2.3.4',
        )
        res = self.client.post(
            AGREEMENT_URL,
            payload,
            format='multipart',
            HTTP_X_FORWARDED_FOR='203.0.113.10, 10.0.0.1',
            HTTP_USER_AGENT='SignFlowTestAgent/1.0',
        )
        self.assertEqual(res.status_code, 201)
        agreement = Agreement.objects.get(pk=res.data['id'])
        self.assertIsNotNone(agreement.verification_code)
        self.assertEqual(len(agreement.document_hash), 64)
        self.assertNotEqual(agreement.document_hash, '0' * 64)
        self.assertEqual(agreement.document_hash, agreement.compute_document_hash())
        self.assertEqual(agreement.submitted_ip, '203.0.113.10')
        self.assertEqual(agreement.submitted_user_agent, 'SignFlowTestAgent/1.0')

    def test_public_verify_endpoint_returns_safe_fields_only(self):
        self.client.force_authenticate(user=self.user)
        mark_national_id_verified(self.user)
        create_res = self.client.post(
            AGREEMENT_URL, base_agreement_payload(self.template.id), format='multipart'
        )
        self.assertEqual(create_res.status_code, 201)
        agreement = Agreement.objects.get(pk=create_res.data['id'])

        # Public (unauthenticated) call
        self.client.force_authenticate(user=None)
        verify_res = self.client.get(f'/api/verify/{agreement.verification_code}/')
        self.assertEqual(verify_res.status_code, 200)
        self.assertTrue(verify_res.data['valid'])
        self.assertEqual(verify_res.data['verification_code'], str(agreement.verification_code))
        self.assertEqual(verify_res.data['document_hash'], agreement.document_hash)
        self.assertEqual(verify_res.data['signer_name'], agreement.your_name)
        self.assertEqual(verify_res.data['national_id_masked'], '••••••••9012')
        self.assertTrue(verify_res.data['national_id_verified'])
        self.assertTrue(len(verify_res.data['events']) >= 1)

        # Ensure private PII fields (and full national_id) are never exposed
        for forbidden_key in (
            'email_account', 'phone_number', 'address', 'national_id',
            'profile_photo', 'photo_of_userID', 'signature', 'submitted_ip',
        ):
            self.assertNotIn(forbidden_key, verify_res.data)

    def test_public_verify_unknown_code_returns_404(self):
        import uuid
        response = self.client.get(f'/api/verify/{uuid.uuid4()}/')
        self.assertEqual(response.status_code, 404)

    def test_summary_pdf_includes_certificate_page(self):
        from pypdf import PdfReader
        self.client.force_authenticate(user=self.user)
        mark_national_id_verified(self.user)
        create_res = self.client.post(
            AGREEMENT_URL, base_agreement_payload(self.template.id), format='multipart'
        )
        agreement = Agreement.objects.get(pk=create_res.data['id'])
        pdf_res = self.client.get(f'/api/agreement/{agreement.id}/pdf/')
        self.assertEqual(pdf_res.status_code, 200)
        pdf_bytes = b''.join(pdf_res.streaming_content)
        self.assertTrue(pdf_bytes.startswith(b'%PDF'))
        reader = PdfReader(io.BytesIO(pdf_bytes))
        # Original template (1 page) + Summary/Signature/Profile + Certificate of Completion
        self.assertGreaterEqual(len(reader.pages), 3)

    def test_media_and_pdf_survive_missing_disk_files(self):
        self.client.force_authenticate(user=self.user)
        mark_national_id_verified(self.user)
        create_res = self.client.post(
            AGREEMENT_URL, base_agreement_payload(self.template.id), format='multipart'
        )
        self.assertEqual(create_res.status_code, 201)
        agreement = Agreement.objects.get(pk=create_res.data['id'])
        self.assertTrue(agreement.signature_data)
        self.assertTrue(agreement.profile_photo_data)

        # Simulate ephemeral Cloud Run restart wiping local media files.
        for field_name in ('signature', 'profile_photo'):
            stored = getattr(agreement, field_name)
            if stored and stored.storage.exists(stored.name):
                stored.storage.delete(stored.name)

        # Authenticated file endpoints must still serve from DB copy.
        for field_name in ('signature', 'profile_photo'):
            file_res = self.client.get(f'/api/agreement/{agreement.id}/file/{field_name}/')
            self.assertEqual(file_res.status_code, 200)
            self.assertTrue(b''.join(file_res.streaming_content))

        # Summary PDF must still render without "(signature not available)".
        pdf_res = self.client.get(f'/api/agreement/{agreement.id}/pdf/')
        self.assertEqual(pdf_res.status_code, 200)
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(b''.join(pdf_res.streaming_content)))
        extracted = '\n'.join(page.extract_text() or '' for page in reader.pages)
        self.assertNotIn('(signature not available)', extracted)


class NationalIDOTPAPITest(AgreementTestBase):
    def test_invalid_fayda_fin_rejected(self):
        self.client.force_authenticate(user=self.user)
        res = self.client.post(SEND_OTP_URL, {'national_id': '12345'}, format='json')
        self.assertEqual(res.status_code, 400)
        res2 = self.client.post(SEND_OTP_URL, {'national_id': '1234567890ab'}, format='json')
        self.assertEqual(res2.status_code, 400)

    def test_submit_without_otp_allowed_with_manual_fan(self):
        self.client.force_authenticate(user=self.user)
        res = self.client.post(
            AGREEMENT_URL, base_agreement_payload(self.template.id), format='multipart'
        )
        self.assertEqual(res.status_code, 201)
        agreement = Agreement.objects.get(pk=res.data['id'])
        self.assertEqual(agreement.national_id, TEST_NATIONAL_ID)
        self.assertFalse(agreement.national_id_verified)
        self.assertEqual(agreement.national_id_method, 'manual')

    def test_send_verify_otp_and_single_use_on_submit(self):
        import os
        from unittest import mock

        self.client.force_authenticate(user=self.user)
        with mock.patch.dict(os.environ, {'OTP_DEMO_MODE': '1'}):
            send_res = self.client.post(
                SEND_OTP_URL,
                {'national_id': TEST_NATIONAL_ID, 'email': 'signer@example.com'},
                format='json',
            )
        self.assertEqual(send_res.status_code, 200)
        code = send_res.data['demo_otp']
        self.assertEqual(len(code), 6)

        # Wrong OTP fails and increments attempts
        bad_res = self.client.post(
            VERIFY_OTP_URL,
            {'national_id': TEST_NATIONAL_ID, 'otp': '000000' if code != '000000' else '111111'},
            format='json',
        )
        self.assertEqual(bad_res.status_code, 400)
        self.assertEqual(NationalIDOTP.objects.first().attempts, 1)

        # Correct OTP verifies
        ok_res = self.client.post(
            VERIFY_OTP_URL,
            {'national_id': TEST_NATIONAL_ID, 'otp': code},
            format='json',
        )
        self.assertEqual(ok_res.status_code, 200)
        self.assertTrue(ok_res.data['verified'])

        # First submission succeeds and consumes OTP
        sub_res = self.client.post(
            AGREEMENT_URL, base_agreement_payload(self.template.id), format='multipart'
        )
        self.assertEqual(sub_res.status_code, 201)
        agreement = Agreement.objects.get(pk=sub_res.data['id'])
        self.assertEqual(agreement.national_id, TEST_NATIONAL_ID)
        self.assertTrue(agreement.national_id_verified)
        self.assertEqual(agreement.national_id_method, 'otp')
        self.assertTrue(NationalIDOTP.objects.first().consumed)

        # Second submission does not reuse consumed OTP (saved as manual/unverified)
        sub_res_2 = self.client.post(
            AGREEMENT_URL, base_agreement_payload(self.template.id), format='multipart'
        )
        self.assertEqual(sub_res_2.status_code, 201)
        agreement_2 = Agreement.objects.get(pk=sub_res_2.data['id'])
        self.assertFalse(agreement_2.national_id_verified)
        self.assertEqual(agreement_2.national_id_method, 'manual')


class FaydaOIDCTests(AgreementTestBase):
    """Tests for VeriFayda 2.0 OIDC / eSignet flow with mocked network calls."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric import rsa

        private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        cls.private_key_pem = private_key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        ).decode('utf-8')
        cls.public_key_pem = private_key.public_key().public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        ).decode('utf-8')

    def setUp(self):
        super().setUp()
        self.client.force_authenticate(user=self.user)

    def test_status_disabled_by_default(self):
        with self.settings(FAYDA_ENABLED=False):
            res = self.client.get('/api/fayda/status/')
        self.assertEqual(res.status_code, 200)
        self.assertFalse(res.data['fayda_enabled'])
        self.assertTrue(res.data['fallback_otp'])

    def test_authorize_returns_503_when_disabled(self):
        with self.settings(FAYDA_ENABLED=False):
            res = self.client.post('/api/fayda/authorize/')
        self.assertEqual(res.status_code, 503)

    def test_client_assertion_is_valid_rs256_jwt(self):
        import jwt as pyjwt
        from agreement import fayda_service

        with self.settings(
            FAYDA_ENABLED=True,
            FAYDA_CLIENT_ID='test-client-id',
            FAYDA_REDIRECT_URI='https://example.com/api/fayda/callback/',
            FAYDA_TOKEN_URL='https://esignet.ida.fayda.et/v1/esignet/oauth/v2/token',
            FAYDA_PRIVATE_KEY_PEM=self.private_key_pem,
        ):
            token = fayda_service.build_client_assertion()
            decoded = pyjwt.decode(
                token,
                self.public_key_pem,
                algorithms=['RS256'],
                audience='https://esignet.ida.fayda.et/v1/esignet/oauth/v2/token',
            )
        self.assertEqual(decoded['iss'], 'test-client-id')
        self.assertEqual(decoded['sub'], 'test-client-id')
        self.assertIn('jti', decoded)

    def test_full_fayda_oidc_flow_and_single_use_binding(self):
        from unittest.mock import patch
        from urllib.parse import parse_qs, urlparse
        from agreement.models import FaydaVerificationSession

        fayda_settings = dict(
            FAYDA_ENABLED=True,
            FAYDA_CLIENT_ID='test-client-id',
            FAYDA_REDIRECT_URI='https://example.com/api/fayda/callback/',
            FAYDA_AUTHORIZE_URL='https://esignet.ida.fayda.et/authorize',
            FAYDA_TOKEN_URL='https://esignet.ida.fayda.et/v1/esignet/oauth/v2/token',
            FAYDA_USERINFO_URL='https://esignet.ida.fayda.et/v1/esignet/oidc/userinfo',
            FAYDA_PRIVATE_KEY_PEM=self.private_key_pem,
            FAYDA_FRONTEND_REDIRECT='/',
        )

        with self.settings(**fayda_settings):
            # 1. Initiate authorize URL
            auth_res = self.client.post('/api/fayda/authorize/')
            self.assertEqual(auth_res.status_code, 200)
            state = auth_res.data['state']
            parsed = urlparse(auth_res.data['authorize_url'])
            qs = parse_qs(parsed.query)
            self.assertEqual(parsed.netloc, 'esignet.ida.fayda.et')
            self.assertEqual(qs['client_id'], ['test-client-id'])
            self.assertEqual(qs['state'], [state])
            self.assertEqual(qs['code_challenge_method'], ['S256'])

            # 2. Simulate Fayda callback with mocked token + userinfo exchange
            mock_claims = {
                'sub': 'fayda-pairwise-sub-12345',
                'name': 'Abebe Kebede Bekele',
                'gender': 'Male',
                'phone_number': '+251911223344',
                'email': 'abebe@example.com',
                'address': {'formatted': 'Bole Subcity', 'locality': 'Addis Ababa', 'country': 'Ethiopian'},
            }
            with (
                patch('agreement.fayda_service.exchange_code_for_tokens', return_value={'access_token': 'tok-123'}),
                patch('agreement.fayda_service.fetch_userinfo', return_value=mock_claims),
            ):
                cb_res = self.client.get('/api/fayda/callback/', {'code': 'auth-code-1', 'state': state})

            self.assertEqual(cb_res.status_code, 302)
            self.assertIn('fayda_verified=1', cb_res['Location'])
            self.assertIn(f'state={state}', cb_res['Location'])

            # 3. Authenticated signer fetches verified session claims
            sess_res = self.client.get(f'/api/fayda/session/{state}/')
            self.assertEqual(sess_res.status_code, 200)
            self.assertTrue(sess_res.data['verified'])
            self.assertEqual(sess_res.data['claims']['name'], 'Abebe Kebede Bekele')

            # 4. Submit agreement using fayda_state (without manual 12-digit FIN)
            payload = base_agreement_payload(self.template.id)
            payload.pop('national_id', None)
            payload['fayda_state'] = state
            sub_res = self.client.post(AGREEMENT_URL, payload, format='multipart')
            self.assertEqual(sub_res.status_code, 201, sub_res.data)

            agreement = Agreement.objects.get(pk=sub_res.data['id'])
            self.assertTrue(agreement.national_id_verified)
            self.assertEqual(agreement.national_id_method, 'fayda_oidc')
            self.assertEqual(agreement.fayda_sub, 'fayda-pairwise-sub-12345')
            self.assertEqual(len(agreement.fayda_claims_hash), 64)
            self.assertTrue(FaydaVerificationSession.objects.get(state=state).consumed)

            # 5. Public verify endpoint confirms Fayda OIDC without exposing fayda_sub
            verify_res = self.client.get(f'/api/verify/{agreement.verification_code}/')
            self.assertEqual(verify_res.status_code, 200)
            self.assertEqual(verify_res.data['national_id_method'], 'fayda_oidc')
            self.assertTrue(verify_res.data['national_id_verified'])
            self.assertNotIn('fayda_sub', verify_res.data)

            # 6. Reusing consumed fayda_state must fail
            payload_2 = base_agreement_payload(self.template.id)
            payload_2.pop('national_id', None)
            payload_2['fayda_state'] = state
            sub_res_2 = self.client.post(AGREEMENT_URL, payload_2, format='multipart')
            self.assertEqual(sub_res_2.status_code, 400)

    def test_callback_rejects_invalid_state(self):
        res = self.client.get('/api/fayda/callback/', {'code': 'abc', 'state': 'does-not-exist'})
        self.assertEqual(res.status_code, 302)
        self.assertIn('fayda_error=invalid_state', res['Location'])
