from datetime import date
from decimal import Decimal
from django.core.exceptions import ValidationError
from django.test import TestCase
from rest_framework.test import APIClient

from accounts.models import User
from company.models import Company
from employees.models import Employee
from leave_management.enums import ApprovalStatus, LeaveStatus
from leave_management.models import LeaveBalance, LeaveType
from leave_management.services import LeaveService


class LeaveEdgeCaseTests(TestCase):
    """Tests for half-day, cross-year, overlap, balance validation, and approval lifecycle."""

    def setUp(self):
        self.client = APIClient()
        resp = self.client.post(
            "/api/auth/register/",
            {
                "company_name": "Leave Corp",
                "email": "hr@leavecorp.io",
                "username": "leave_hr",
                "password": "Password123!",
                "confirm_password": "Password123!",
            },
            format="json",
        )
        self.assertEqual(resp.status_code, 201)
        self.company = Company.objects.get(company_name="Leave Corp")
        self.user = User.objects.get(email="hr@leavecorp.io")
        self.employee = Employee.objects.filter(company=self.company).first()
        self.leave_type = LeaveType.objects.filter(company=self.company).first()
        self.service = LeaveService(employee=self.employee)

    def test_multiday_half_day_rejected_and_single_day_half_day_succeeds(self):
        with self.assertRaises(ValidationError):
            self.service.apply_leave(
                leave_type=self.leave_type,
                start_date=date(2026, 6, 1),
                end_date=date(2026, 6, 5),
                is_half_day=True,
                reason="Invalid multi-day half day",
            )

        req = self.service.apply_leave(
            leave_type=self.leave_type,
            start_date=date(2026, 6, 1),
            end_date=date(2026, 6, 1),
            is_half_day=True,
            reason="Doctor visit",
        )
        self.assertEqual(req.total_days, Decimal("0.5"))

    def test_cross_year_leave_splits_deduction_and_restores_on_cancel(self):
        req = self.service.apply_leave(
            leave_type=self.leave_type,
            start_date=date(2026, 12, 30),
            end_date=date(2027, 1, 2),
            is_half_day=False,
            reason="New Year break",
        )
        self.assertEqual(req.total_days, Decimal("4"))

        self.service.approve_leave(
            leave_request=req,
            approved_by=self.user,
            approval_reason="Approved",
        )

        bal_2026 = LeaveBalance.objects.get(employee=self.employee, leave_type=self.leave_type, year=2026)
        bal_2027 = LeaveBalance.objects.get(employee=self.employee, leave_type=self.leave_type, year=2027)
        self.assertEqual(bal_2026.used_days, Decimal("2"))
        self.assertEqual(bal_2027.used_days, Decimal("2"))

        self.service.cancel_leave(leave_request=req, remarks="Plans changed")
        bal_2026.refresh_from_db()
        bal_2027.refresh_from_db()
        self.assertEqual(bal_2026.used_days, Decimal("0"))
        self.assertEqual(bal_2027.used_days, Decimal("0"))

    def test_overlap_and_insufficient_balance_rejected(self):
        req = self.service.apply_leave(
            leave_type=self.leave_type,
            start_date=date(2026, 8, 10),
            end_date=date(2026, 8, 12),
            reason="Family trip",
        )
        self.assertEqual(req.approval_status, ApprovalStatus.PENDING)

        with self.assertRaises(ValidationError):
            self.service.apply_leave(
                leave_type=self.leave_type,
                start_date=date(2026, 8, 11),
                end_date=date(2026, 8, 13),
                reason="Overlapping",
            )

        with self.assertRaises(ValidationError):
            self.service.apply_leave(
                leave_type=self.leave_type,
                start_date=date(2026, 9, 1),
                end_date=date(2026, 12, 31),
                reason="Too many days",
            )

        self.service.reject_leave(leave_request=req, approved_by=self.user, approval_reason="Busy sprint")
        self.assertEqual(req.leave_status, LeaveStatus.REJECTED)
