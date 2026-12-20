from django.test import TestCase
from rest_framework.test import APIClient

from accounts.models import User


class DataExchangeTests(TestCase):
    """Tests for data export format parameter handling, templates, and import history."""

    def setUp(self):
        self.client = APIClient()
        resp = self.client.post(
            "/api/auth/register/",
            {
                "company_name": "Export Corp",
                "email": "data@exportcorp.io",
                "username": "data_admin",
                "password": "Password123!",
                "confirm_password": "Password123!",
            },
            format="json",
        )
        self.assertEqual(resp.status_code, 201)
        self.user = User.objects.get(email="data@exportcorp.io")
        self.client.force_authenticate(user=self.user)

    def test_export_with_format_query_param_returns_200(self):
        csv_resp = self.client.get("/api/data-exchange/export/?module=employees&format=csv")
        self.assertEqual(csv_resp.status_code, 200)
        self.assertIn("text/csv", csv_resp["Content-Type"])

        excel_resp = self.client.get("/api/data-exchange/export/?module=employees&format=excel")
        self.assertEqual(excel_resp.status_code, 200)
        self.assertIn("spreadsheetml", excel_resp["Content-Type"])

    def test_template_download_and_import_history(self):
        tpl_resp = self.client.get("/api/data-exchange/import/template/employees/")
        self.assertEqual(tpl_resp.status_code, 200)

        hist_resp = self.client.get("/api/data-exchange/import/history/")
        self.assertEqual(hist_resp.status_code, 200)
        self.assertEqual(hist_resp.json(), [])
