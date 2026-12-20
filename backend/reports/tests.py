from django.test import TestCase
from rest_framework.test import APIClient

from accounts.models import User


class ReportsAndNotificationsTests(TestCase):
    """Smoke tests for all report summaries and notification endpoints."""

    def setUp(self):
        self.client = APIClient()
        resp = self.client.post(
            "/api/auth/register/",
            {
                "company_name": "Reports Corp",
                "email": "rep@reportscorp.io",
                "username": "rep_admin",
                "password": "Password123!",
                "confirm_password": "Password123!",
            },
            format="json",
        )
        self.assertEqual(resp.status_code, 201)
        self.user = User.objects.get(email="rep@reportscorp.io")
        self.client.force_authenticate(user=self.user)

    def test_all_report_and_notification_endpoints(self):
        urls = [
            "/api/reports/employees/summary/",
            "/api/reports/employees/register/",
            "/api/reports/attendance/dashboard/",
            "/api/reports/attendance/monthly/?month=12&year=2026",
            "/api/reports/leave/summary/",
            "/api/reports/payroll/summary/",
            "/api/reports/payroll/register/?month=12&year=2026",
            "/api/reports/inventory/summary/",
            "/api/reports/payments/summary/",
            "/api/notifications/",
            "/api/notifications/unread-count/",
        ]
        for url in urls:
            r = self.client.get(url)
            self.assertEqual(r.status_code, 200, f"{url} returned {r.status_code}: {r.content}")
