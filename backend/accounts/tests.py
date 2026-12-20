from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from accounts.models import User


class AccountsEdgeCaseTests(TestCase):
    """Tests for workspace registration, token refresh, and scoped password reset."""

    def setUp(self):
        self.client = APIClient()

    def _register_company(self, company_name="Test Corp", email="founder@testcorp.io", username="founder1"):
        resp = self.client.post(
            "/api/auth/register/",
            {
                "company_name": company_name,
                "email": email,
                "username": username,
                "password": "Password123!",
                "confirm_password": "Password123!",
                "phone_number": "+919876543210",
            },
            format="json",
        )
        self.assertEqual(resp.status_code, 201, resp.content)
        return resp.json()

    def test_register_login_and_refresh_token(self):
        self._register_company()
        login_resp = self.client.post(
            "/api/auth/login/",
            {"email": "founder@testcorp.io", "password": "Password123!"},
            format="json",
        )
        self.assertEqual(login_resp.status_code, 200)
        tokens = login_resp.json()["tokens"]

        refresh_resp = self.client.post(
            "/api/auth/token/refresh/",
            {"refresh": tokens["refresh"]},
            format="json",
        )
        self.assertEqual(refresh_resp.status_code, 200)
        self.assertIn("access", refresh_resp.json())

    @override_settings(DEBUG=True)
    def test_forgot_password_token_is_scoped_and_single_use(self):
        self._register_company()
        forgot_resp = self.client.post(
            "/api/auth/forgot-password/",
            {"email": "founder@testcorp.io"},
            format="json",
        )
        self.assertEqual(forgot_resp.status_code, 200)
        reset_token = forgot_resp.json().get("reset_token")
        self.assertTrue(reset_token)

        # Reset token MUST NOT authenticate against protected APIs
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {reset_token}")
        me_resp = self.client.get("/api/auth/me/")
        self.assertEqual(me_resp.status_code, 401)
        self.client.credentials()

        # First reset succeeds
        reset_resp = self.client.post(
            "/api/auth/reset-password/",
            {
                "token": reset_token,
                "new_password": "NewPassword456!",
                "confirm_new_password": "NewPassword456!",
            },
            format="json",
        )
        self.assertEqual(reset_resp.status_code, 200)

        # Reusing the same reset token fails
        reuse_resp = self.client.post(
            "/api/auth/reset-password/",
            {
                "token": reset_token,
                "new_password": "AnotherPassword789!",
                "confirm_new_password": "AnotherPassword789!",
            },
            format="json",
        )
        self.assertEqual(reuse_resp.status_code, 400)

        # New password works for login
        login_resp = self.client.post(
            "/api/auth/login/",
            {"email": "founder@testcorp.io", "password": "NewPassword456!"},
            format="json",
        )
        self.assertEqual(login_resp.status_code, 200)

    @override_settings(DEBUG=False)
    def test_forgot_password_does_not_leak_token_in_production(self):
        self._register_company()
        forgot_resp = self.client.post(
            "/api/auth/forgot-password/",
            {"email": "founder@testcorp.io"},
            format="json",
        )
        self.assertEqual(forgot_resp.status_code, 200)
        self.assertNotIn("reset_token", forgot_resp.json())
