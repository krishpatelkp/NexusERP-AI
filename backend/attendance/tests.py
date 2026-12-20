from datetime import datetime, time, timedelta
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import User, Role
from attendance.models import Attendance, AttendanceStatus
from attendance.services import AttendanceCalculationService
from company.models import Company
from employees.models import Department, Designation, Employee, EmployeeShiftAssignment, Shift


class AttendanceEdgeCaseTests(TestCase):
    """Tests for attendance check-in/out, tenant isolation, and overnight shifts."""

    def setUp(self):
        self.client = APIClient()

        # Company A + founder (with employee profile) + regular employee
        reg_a = self.client.post(
            "/api/auth/register/",
            {
                "company_name": "Alpha Co",
                "email": "alpha@alpha.io",
                "username": "alpha_admin",
                "password": "Password123!",
                "confirm_password": "Password123!",
            },
            format="json",
        )
        self.assertEqual(reg_a.status_code, 201)
        self.company_a = Company.objects.get(company_name="Alpha Co")
        self.admin_a = User.objects.get(email="alpha@alpha.io")

        # User in Company A without an employee_profile
        self.unlinked_admin_a = User.objects.create_user(
            email="unlinked@alpha.io",
            username="unlinked_a",
            password="Password123!",
            company=self.company_a,
            is_staff=True,
        )

        # Second employee in Company A + linked user with non-admin role
        dept_a = Department.objects.filter(company=self.company_a).first()
        desig_a = Designation.objects.filter(company=self.company_a).first()
        emp_role_a = Role.objects.get(
            company=self.company_a,
            role_code="EMPLOYEE",
        )
        self.user_emp_a = User.objects.create_user(
            email="emp_a@alpha.io",
            username="emp_a",
            password="Password123!",
            company=self.company_a,
            role=emp_role_a,
        )
        self.emp_a = Employee.objects.create(
            company=self.company_a,
            user_account=self.user_emp_a,
            first_name="Alice",
            last_name="A",
            email="emp_a@alpha.io",
            phone="+919800000001",
            gender="Female",
            marital_status="Single",
            date_of_birth="1995-01-01",
            department=dept_a,
            designation=desig_a,
            joining_date="2026-01-01",
        )

        # Company B + employee
        reg_b = self.client.post(
            "/api/auth/register/",
            {
                "company_name": "Beta Co",
                "email": "beta@beta.io",
                "username": "beta_admin",
                "password": "Password123!",
                "confirm_password": "Password123!",
            },
            format="json",
        )
        self.assertEqual(reg_b.status_code, 201)
        self.company_b = Company.objects.get(company_name="Beta Co")
        self.emp_b = Employee.objects.filter(company=self.company_b).first()

    def test_checkin_without_employee_profile_does_not_crash(self):
        self.client.force_authenticate(user=self.unlinked_admin_a)
        resp = self.client.post("/api/attendance/check-in/", {}, format="json")
        self.assertEqual(resp.status_code, 200, resp.content)
        self.assertEqual(resp.json()["attendance"]["status"], AttendanceStatus.PRESENT)

        out_resp = self.client.post("/api/attendance/check-out/", {}, format="json")
        self.assertEqual(out_resp.status_code, 200, out_resp.content)
        self.assertIn("attendance", out_resp.json())

    def test_cross_tenant_checkin_idor_blocked(self):
        self.client.force_authenticate(user=self.admin_a)
        resp = self.client.post(
            "/api/attendance/check-in/",
            {"employee": self.emp_b.id},
            format="json",
        )
        self.assertEqual(resp.status_code, 400)

    def test_regular_employee_cannot_checkin_colleague(self):
        founder_emp_a = Employee.objects.filter(company=self.company_a, user_account=self.admin_a).first()
        self.client.force_authenticate(user=self.user_emp_a)
        resp = self.client.post(
            "/api/attendance/check-in/",
            {"employee": founder_emp_a.id},
            format="json",
        )
        self.assertEqual(resp.status_code, 400)

    def test_duplicate_checkin_and_checkout_before_checkin_rejected(self):
        self.client.force_authenticate(user=self.user_emp_a)
        out_first = self.client.post("/api/attendance/check-out/", {}, format="json")
        self.assertEqual(out_first.status_code, 400)

        in1 = self.client.post("/api/attendance/check-in/", {}, format="json")
        self.assertEqual(in1.status_code, 200)

        in2 = self.client.post("/api/attendance/check-in/", {}, format="json")
        self.assertEqual(in2.status_code, 400)

    def test_overnight_shift_checkout_and_overtime(self):
        night_shift = Shift.objects.create(
            company=self.company_a,
            shift_name="Night Shift",
            shift_code="NIGHT",
            start_time=time(22, 0),
            end_time=time(6, 0),
            grace_minutes=15,
            is_active=True,
        )
        EmployeeShiftAssignment.objects.create(
            employee=self.emp_a,
            shift=night_shift,
            effective_from="2026-01-01",
            is_active=True,
        )

        service = AttendanceCalculationService(employee=self.emp_a)
        check_in_dt = timezone.make_aware(datetime(2026, 12, 10, 22, 0))
        check_out_dt = timezone.make_aware(datetime(2026, 12, 11, 6, 30))

        att_in = service.process_check_in(check_in=check_in_dt)
        self.assertEqual(att_in.status, AttendanceStatus.PRESENT)
        self.assertEqual(att_in.late_minutes, 0)

        att_out = service.process_check_out(check_out=check_out_dt)
        self.assertEqual(att_out.id, att_in.id)
        self.assertEqual(att_out.working_minutes, 510)
        self.assertEqual(att_out.overtime_minutes, 30)
        self.assertEqual(att_out.early_exit_minutes, 0)
        self.assertEqual(att_out.status, AttendanceStatus.PRESENT)
