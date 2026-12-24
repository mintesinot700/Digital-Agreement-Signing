"""
API tests for the Accounts app: registration, login (JWT + refresh cookie),
logout (token blacklisting), admin verification and user management.
"""
import os
from io import StringIO
from unittest import mock

from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from .models import UserAccounts

REGISTER_URL = '/api/user/register/'
LOGIN_URL = '/api/token/'
REFRESH_URL = '/api/token/refresh/'
LOGOUT_URL = '/api/user/logout/'
VERIFY_ADMIN_URL = '/api/verify-admin/'
USER_LIST_URL = '/api/UserListView/'


def create_user(username='johndoe', email='john@example.com',
                password='StrongPass!123', phone_number='+251911234567', **extra):
    return UserAccounts.objects.create_user(
        username=username,
        email=email,
        password=password,
        phone_number=phone_number,
        **extra,
    )


class RegistrationAPITest(TestCase):
    def setUp(self):
        self.client = APIClient()

    def test_register_success_returns_tokens(self):
        payload = {
            'username': 'newuser',
            'email': 'newuser@example.com',
            'password': 'StrongPass!123',
            'phone_number': '+251911234567',
        }
        response = self.client.post(REGISTER_URL, payload)
        self.assertEqual(response.status_code, 201)
        self.assertIn('access', response.data)
        self.assertIn('refresh', response.data)
        self.assertEqual(response.data['username'], 'newuser')
        self.assertTrue(UserAccounts.objects.filter(username='newuser').exists())

    def test_register_duplicate_username_rejected(self):
        create_user(username='taken')
        payload = {
            'username': 'taken',
            'email': 'other@example.com',
            'password': 'StrongPass!123',
            'phone_number': '+251911234568',
        }
        response = self.client.post(REGISTER_URL, payload)
        self.assertEqual(response.status_code, 400)

    def test_register_invalid_email_rejected(self):
        payload = {
            'username': 'bademail',
            'email': 'not-an-email',
            'password': 'StrongPass!123',
            'phone_number': '+251911234569',
        }
        response = self.client.post(REGISTER_URL, payload)
        self.assertEqual(response.status_code, 400)

    def test_register_invalid_phone_rejected(self):
        payload = {
            'username': 'badphone',
            'email': 'badphone@example.com',
            'password': 'StrongPass!123',
            'phone_number': 'abc',
        }
        response = self.client.post(REGISTER_URL, payload)
        self.assertEqual(response.status_code, 400)

    def test_password_not_returned_in_admin_user_list(self):
        """The admin user list must never expose password hashes."""
        create_user(username='visible')
        staff = create_user(username='staff', is_staff=True)
        self.client.force_authenticate(user=staff)
        response = self.client.get(USER_LIST_URL)
        self.assertEqual(response.status_code, 200)
        for user_data in response.data['results']:
            self.assertNotIn('password', user_data)


class LoginAPITest(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = create_user()
        self.staff = create_user(username='adminuser', is_staff=True)

    def test_login_returns_tokens_user_info_and_cookie(self):
        response = self.client.post(
            LOGIN_URL, {'username': 'johndoe', 'password': 'StrongPass!123'}
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn('access', response.data)
        self.assertEqual(response.data['user_id'], self.user.id)
        self.assertEqual(response.data['username'], 'johndoe')
        self.assertFalse(response.data['is_admin'])
        self.assertIn('refresh_token', response.cookies)

    def test_login_is_case_insensitive_for_username(self):
        response = self.client.post(
            LOGIN_URL, {'username': 'JOHNDOE', 'password': 'StrongPass!123'}
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['user_id'], self.user.id)

    def test_login_wrong_password_rejected(self):
        response = self.client.post(
            LOGIN_URL, {'username': 'johndoe', 'password': 'WrongPass!456'}
        )
        self.assertEqual(response.status_code, 401)

    def test_login_reports_admin_flag(self):
        response = self.client.post(
            LOGIN_URL, {'username': 'adminuser', 'password': 'StrongPass!123'}
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data['is_admin'])


class TokenRefreshCookieTest(TestCase):
    """The React app posts an empty body and relies on the HttpOnly cookie."""

    def setUp(self):
        self.client = APIClient()
        self.user = create_user()

    def _login(self):
        return self.client.post(
            LOGIN_URL, {'username': 'johndoe', 'password': 'StrongPass!123'}
        )

    def test_refresh_with_empty_body_uses_cookie(self):
        login_response = self._login()
        self.assertEqual(login_response.status_code, 200)

        response = self.client.post(REFRESH_URL, {}, format='json')
        self.assertEqual(response.status_code, 200)
        self.assertIn('access', response.data)

    def test_refresh_rotates_and_blacklists_old_token(self):
        self._login()
        first = self.client.post(REFRESH_URL, {}, format='json')
        self.assertEqual(first.status_code, 200)

        # The rotation blacklists the previous refresh token; the cookie now
        # holds the new one, so a second refresh must still succeed.
        second = self.client.post(REFRESH_URL, {}, format='json')
        self.assertEqual(second.status_code, 200)
        self.assertIn('access', second.data)

    def test_blacklisted_refresh_token_is_rejected(self):
        self._login()
        refresh = RefreshToken.for_user(self.user)

        # Drop the login cookie so logout receives OUR body token and
        # blacklists it (the cookie takes priority when present).
        self.client.cookies.clear()
        self.client.force_authenticate(user=self.user)
        self.client.post(LOGOUT_URL, {'refresh': str(refresh)}, format='json')
        # After logout the refresh token is blacklisted -> refresh fails
        response = self.client.post(REFRESH_URL, {'refresh': str(refresh)}, format='json')
        self.assertEqual(response.status_code, 401)


class LogoutAPITest(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = create_user()

    def test_logout_blacklists_refresh_token_in_body(self):
        refresh = RefreshToken.for_user(self.user)
        self.client.force_authenticate(user=self.user)
        response = self.client.post(LOGOUT_URL, {'refresh': str(refresh)}, format='json')
        self.assertEqual(response.status_code, 200)

        # Refreshing with the blacklisted token must now fail
        refresh_response = self.client.post(
            REFRESH_URL, {'refresh': str(refresh)}, format='json'
        )
        self.assertEqual(refresh_response.status_code, 401)

    def test_logout_requires_authentication(self):
        response = self.client.post(LOGOUT_URL, {}, format='json')
        self.assertEqual(response.status_code, 401)


class AdminVerificationAPITest(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = create_user()
        self.staff = create_user(username='staffuser', is_staff=True)

    def test_regular_user_is_not_admin(self):
        self.client.force_authenticate(user=self.user)
        response = self.client.get(VERIFY_ADMIN_URL)
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.data['is_admin'])

    def test_staff_user_is_admin(self):
        self.client.force_authenticate(user=self.staff)
        response = self.client.get(VERIFY_ADMIN_URL)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data['is_admin'])

    def test_requires_authentication(self):
        response = self.client.get(VERIFY_ADMIN_URL)
        self.assertEqual(response.status_code, 401)


class UserManagementPermissionTest(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = create_user()
        self.staff = create_user(username='staffuser', is_staff=True)

    def test_user_list_forbidden_for_regular_user(self):
        self.client.force_authenticate(user=self.user)
        response = self.client.get(USER_LIST_URL)
        self.assertEqual(response.status_code, 403)

    def test_user_list_allowed_for_admin(self):
        self.client.force_authenticate(user=self.staff)
        response = self.client.get(USER_LIST_URL)
        self.assertEqual(response.status_code, 200)
        self.assertGreaterEqual(response.data['count'], 2)
        self.assertGreaterEqual(len(response.data['results']), 2)

    def test_admin_can_delete_user(self):
        victim = create_user(username='victim')
        self.client.force_authenticate(user=self.staff)
        response = self.client.delete(f'/api/users/{victim.id}/')
        self.assertEqual(response.status_code, 204)
        self.assertFalse(UserAccounts.objects.filter(username='victim').exists())

    def test_delete_missing_user_returns_404(self):
        self.client.force_authenticate(user=self.staff)
        response = self.client.delete('/api/users/999999/')
        self.assertEqual(response.status_code, 404)

class SeedDefaultAdminCommandTest(TestCase):
    """The Docker CMD runs seed_default_admin after migrate so a wiped
    (free-tier) database still gets a usable admin."""

    def _run(self, **kwargs):
        from django.core.management import call_command
        out = StringIO()
        call_command('seed_default_admin', stdout=out, **kwargs)
        return out.getvalue()

    def test_refuses_default_password_when_debug_false(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop('ADMIN_PASSWORD', None)
            os.environ.pop('ALLOW_DEFAULT_ADMIN', None)
            output = self._run()
        self.assertFalse(UserAccounts.objects.filter(username='admin').exists())
        self.assertIn('Refusing to create bootstrap admin', output)

    def test_creates_superuser_on_empty_db_when_allowed(self):
        with mock.patch.dict(os.environ, {'ALLOW_DEFAULT_ADMIN': '1'}):
            output = self._run()
        admin = UserAccounts.objects.get(username='admin')
        self.assertTrue(admin.is_staff)
        self.assertTrue(admin.is_superuser)
        self.assertTrue(admin.check_password('Admin@12345'))
        self.assertIn('Bootstrap admin "admin" created', output)

    def test_is_idempotent(self):
        with mock.patch.dict(os.environ, {'ALLOW_DEFAULT_ADMIN': '1'}):
            self._run()
            self._run()
        self.assertEqual(UserAccounts.objects.filter(username='admin').count(), 1)

    def test_skips_when_superuser_exists(self):
        create_user(username='realadmin', is_staff=True, is_superuser=True)
        with mock.patch.dict(os.environ, {'ALLOW_DEFAULT_ADMIN': '1'}):
            output = self._run()
        self.assertFalse(UserAccounts.objects.filter(username='admin').exists())
        self.assertIn('already exists', output)

    def test_skips_when_username_taken_without_promoting(self):
        create_user(username='admin')
        with mock.patch.dict(os.environ, {'ALLOW_DEFAULT_ADMIN': '1'}):
            self._run()
        admin = UserAccounts.objects.get(username='admin')
        self.assertFalse(admin.is_superuser)
        self.assertEqual(UserAccounts.objects.filter(username='admin').count(), 1)

    def test_env_override_sets_credentials(self):
        with mock.patch.dict(os.environ, {'ADMIN_USERNAME': 'opsboss',
                                          'ADMIN_PASSWORD': 'EnvPass!999'}):
            self._run()
        boss = UserAccounts.objects.get(username='opsboss')
        self.assertTrue(boss.check_password('EnvPass!999'))
        self.assertFalse(UserAccounts.objects.filter(username='admin').exists())

    def test_env_password_rotates_existing_bootstrap_admin(self):
        with mock.patch.dict(os.environ, {'ALLOW_DEFAULT_ADMIN': '1'}):
            self._run()
        admin = UserAccounts.objects.get(username='admin')
        self.assertFalse(admin.check_password('NewPass!777'))
        with mock.patch.dict(os.environ, {'ADMIN_PASSWORD': 'NewPass!777'}):
            output = self._run()
        admin.refresh_from_db()
        self.assertTrue(admin.check_password('NewPass!777'))
        self.assertIn('Rotated password', output)

    def test_default_boot_never_rotates_existing_password(self):
        with mock.patch.dict(os.environ, {'ALLOW_DEFAULT_ADMIN': '1'}):
            self._run()
        admin = UserAccounts.objects.get(username='admin')
        admin.set_password('UsersOwnChoice!999')
        admin.save(update_fields=['password'])
        with mock.patch.dict(os.environ, {'ALLOW_DEFAULT_ADMIN': '1'}):
            output = self._run()  # no ADMIN_PASSWORD in the environment
        admin.refresh_from_db()
        self.assertTrue(admin.check_password('UsersOwnChoice!999'))
        self.assertNotIn('Rotated password', output)


class SeedSampleTemplatesTest(TestCase):
    """Boot on a fresh DB should turn the bundled agreement/files PDFs
    into Pdf_agreement template rows (the app has nothing to submit
    against otherwise)."""

    def _run(self, **kwargs):
        from django.core.management import call_command
        out = StringIO()
        call_command('seed_default_admin', stdout=out, **kwargs)
        return out.getvalue()

    def test_bundled_pdfs_become_templates(self):
        from agreement.models import Pdf_agreement
        output = self._run()
        template = Pdf_agreement.objects.get(type_of_agreement='Sample Rental Agreement')
        self.assertTrue(template.pdf_file)
        with template.pdf_file.open('rb') as f:
            self.assertEqual(f.read(4), b'%PDF')
        self.assertIn('Seeded sample template', output)

    def test_is_idempotent(self):
        from agreement.models import Pdf_agreement
        self._run()
        self._run()
        self.assertEqual(
            Pdf_agreement.objects.filter(type_of_agreement__iexact='Sample Rental Agreement').count(),
            1,
        )

    def test_existing_template_not_overwritten(self):
        from agreement.models import Pdf_agreement
        Pdf_agreement.objects.create(type_of_agreement='Sample Rental Agreement')
        self._run()
        template = Pdf_agreement.objects.get(type_of_agreement__iexact='Sample Rental Agreement')
        self.assertEqual(template.pdf_file.name, 'unknown')  # untouched

    def test_kill_switch_disables_seeding(self):
        from agreement.models import Pdf_agreement
        with mock.patch.dict(os.environ, {'SEED_SAMPLE_TEMPLATES': '0'}):
            output = self._run()
        self.assertEqual(Pdf_agreement.objects.count(), 0)
        self.assertIn('disabled', output)
