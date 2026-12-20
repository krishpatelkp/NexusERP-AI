from datetime import date
from decimal import Decimal
from django.core.exceptions import ValidationError
from django.test import TestCase
from rest_framework.test import APIClient

from accounts.models import User
from company.models import Company
from employees.models import Employee
from leave_management.models import LeaveType
from leave_management.services import LeaveService
from payroll.models import (
    CalculationType,
    ComponentType,
    EmployeeSalary,
    PayrollCycleStatus,
    PayrollRunStatus,
    Payslip,
    SalaryComponent,
    SalaryStructure,
    SalaryStructureComponent,
)
from payroll.services import PayrollService


class PayrollEdgeCaseTests(TestCase):
    """Tests for payroll cycle/run workflow, unpaid leave LOP, and negative net floor."""

    def setUp(self):
        self.client = APIClient()
        resp = self.client.post(
            "/api/auth/register/",
            {
                "company_name": "Pay Corp",
                "email": "pay@paycorp.io",
                "username": "pay_admin",
                "password": "Password123!",
                "confirm_password": "Password123!",
            },
            format="json",
        )
        self.assertEqual(resp.status_code, 201)
        self.company = Company.objects.get(company_name="Pay Corp")
        self.user = User.objects.get(email="pay@paycorp.io")
        self.employee = Employee.objects.filter(company=self.company).first()
        self.service = PayrollService(company=self.company, user=self.user)

        self.structure = SalaryStructure.objects.create(
            company=self.company,
            name="Standard Engineering",
            effective_from=date(2026, 1, 1),
        )
        basic = SalaryComponent.objects.create(
            company=self.company,
            name="Test Basic Pay",
            code="TEST_BASIC",
            component_type=ComponentType.EARNING,
            calculation_type=CalculationType.PERCENTAGE,
            default_value=Decimal("100"),
        )
        pt = SalaryComponent.objects.create(
            company=self.company,
            name="Test Professional Tax",
            code="TEST_PT",
            component_type=ComponentType.DEDUCTION,
            calculation_type=CalculationType.FIXED,
            default_value=Decimal("200"),
        )
        SalaryStructureComponent.objects.create(
            structure=self.structure,
            component=basic,
            display_order=1,
        )
        SalaryStructureComponent.objects.create(
            structure=self.structure,
            component=pt,
            display_order=2,
        )
        EmployeeSalary.objects.filter(company=self.company, employee=self.employee).update(is_active=False)
        EmployeeSalary.objects.create(
            company=self.company,
            employee=self.employee,
            structure=self.structure,
            basic_salary=Decimal("30000.00"),
            effective_from=date(2026, 1, 1),
        )

    def test_payroll_lifecycle_and_lop_deduction(self):
        unpaid_type, _ = LeaveType.objects.get_or_create(
            company=self.company,
            leave_code="LOP",
            defaults={
                "leave_name": "Loss of Pay",
                "max_days_per_year": 30,
                "max_consecutive_days": 30,
                "is_paid": False,
            },
        )
        leave_svc = LeaveService(employee=self.employee)
        lv = leave_svc.apply_leave(
            leave_type=unpaid_type,
            start_date=date(2026, 5, 10),
            end_date=date(2026, 5, 12),
            reason="Unpaid leave",
        )
        leave_svc.approve_leave(leave_request=lv, approved_by=self.user, approval_reason="OK")

        cycle = self.service.create_payroll_cycle(
            month=5,
            year=2026,
            start_date=date(2026, 5, 1),
            end_date=date(2026, 5, 31),
            total_working_days=30,
        )
        with self.assertRaises(ValidationError):
            self.service.create_payroll_cycle(
                month=5,
                year=2026,
                start_date=date(2026, 5, 1),
                end_date=date(2026, 5, 31),
                total_working_days=30,
            )

        self.service.activate_payroll_cycle(cycle=cycle)
        self.assertEqual(cycle.status, PayrollCycleStatus.ACTIVE)

        run = self.service.create_payroll_run(cycle=cycle)
        self.service.process_payroll_run(payroll_run=run)
        self.assertEqual(run.status, PayrollRunStatus.PROCESSED)

        payslip = Payslip.objects.get(payroll_run=run, employee=self.employee)
        self.assertEqual(payslip.loss_of_pay_days, Decimal("3.0"))
        self.assertEqual(payslip.present_days, Decimal("27.0"))
        # Gross 30000 - PT 200 - LOP (30000 * 3 / 30 = 3000) = 26800
        self.assertEqual(payslip.net_salary, Decimal("26800.00"))

        self.service.approve_payroll_run(payroll_run=run)
        self.service.finalize_payroll_run(payroll_run=run)
        self.assertEqual(run.status, PayrollRunStatus.FINALIZED)

    def test_negative_net_salary_clamped_to_zero(self):
        emp_sal = EmployeeSalary.objects.get(employee=self.employee, is_active=True)
        emp_sal.basic_salary = Decimal("100.00")
        emp_sal.save()

        cycle = self.service.create_payroll_cycle(
            month=6,
            year=2026,
            start_date=date(2026, 6, 1),
            end_date=date(2026, 6, 30),
            total_working_days=30,
        )
        self.service.activate_payroll_cycle(cycle=cycle)
        run = self.service.create_payroll_run(cycle=cycle)
        self.service.process_payroll_run(payroll_run=run)

        payslip = Payslip.objects.get(payroll_run=run, employee=self.employee)
        self.assertEqual(payslip.net_salary, Decimal("0.00"))

    def test_default_unpaid_leave_seeded_and_salary_revision_plus_audited_adjustments(self):
        # 1. Unpaid Leave (LOP) is seeded on company registration
        lop_type = LeaveType.objects.filter(company=self.company, leave_code="LOP").first()
        self.assertIsNotNone(lop_type)
        self.assertFalse(lop_type.is_paid)

        # 2. Revise salary via API -> old EmployeeSalary deactivated, new created, employee synced
        self.client.force_authenticate(user=self.user)
        rev_resp = self.client.post(
            f"/api/payroll/employees/{self.employee.id}/salary/",
            {"basic_salary": "45000.00", "remarks": "Mid-year increment"},
            format="json",
        )
        self.assertEqual(rev_resp.status_code, 200)
        self.employee.refresh_from_db()
        self.assertEqual(self.employee.basic_salary, Decimal("45000.00"))
        self.assertEqual(
            EmployeeSalary.objects.filter(company=self.company, employee=self.employee, is_active=True).count(),
            1,
        )

        # 3. Create & process cycle -> picks up revised salary (45000 - 200 PT = 44800)
        cycle = self.service.create_payroll_cycle(
            month=7,
            year=2026,
            start_date=date(2026, 7, 1),
            end_date=date(2026, 7, 31),
            total_working_days=30,
        )
        self.service.activate_payroll_cycle(cycle=cycle)
        run = self.service.create_payroll_run(cycle=cycle)
        self.service.process_payroll_run(payroll_run=run)
        payslip = Payslip.objects.get(payroll_run=run, employee=self.employee)
        self.assertEqual(payslip.net_salary, Decimal("44800.00"))

        # 4. Apply audited Bonus (+5000) and Manual Deduction (-1000) on Processed run
        bonus_resp = self.client.post(
            f"/api/payroll/payslips/{payslip.id}/adjust/",
            {
                "adjustment_type": "Earning",
                "title": "Spot Bonus",
                "amount": "5000.00",
                "reason": "Q2 launch delivery bonus",
            },
            format="json",
        )
        self.assertEqual(bonus_resp.status_code, 201)
        ded_resp = self.client.post(
            f"/api/payroll/payslips/{payslip.id}/adjust/",
            {
                "adjustment_type": "Deduction",
                "title": "Advance Recovery",
                "amount": "1000.00",
                "reason": "Travel advance settlement",
            },
            format="json",
        )
        self.assertEqual(ded_resp.status_code, 201)
        payslip.refresh_from_db()
        run.refresh_from_db()
        # 45000 + 5000 = 50000 gross; 200 + 1000 = 1200 ded; net = 48800
        self.assertEqual(payslip.gross_salary, Decimal("50000.00"))
        self.assertEqual(payslip.total_deductions, Decimal("1200.00"))
        self.assertEqual(payslip.net_salary, Decimal("48800.00"))
        self.assertEqual(run.total_net, Decimal("48800.00"))

        # 5. Remove deduction while Processed -> recalculates accurately (49800)
        adj_id = ded_resp.data["adjustment"]["id"]
        del_resp = self.client.delete(f"/api/payroll/adjustments/{adj_id}/")
        self.assertEqual(del_resp.status_code, 200)
        payslip.refresh_from_db()
        self.assertEqual(payslip.net_salary, Decimal("49800.00"))

        # 6. Once Approved/Finalized, adjustments and removals are strictly blocked
        self.service.approve_payroll_run(payroll_run=run)
        blocked_add = self.client.post(
            f"/api/payroll/payslips/{payslip.id}/adjust/",
            {
                "adjustment_type": "Earning",
                "title": "Late Bonus",
                "amount": "500.00",
                "reason": "Should fail after approval",
            },
            format="json",
        )
        self.assertEqual(blocked_add.status_code, 400)
        bonus_id = bonus_resp.data["adjustment"]["id"]
        blocked_del = self.client.delete(f"/api/payroll/adjustments/{bonus_id}/")
        self.assertEqual(blocked_del.status_code, 400)

        # 7. Cross-company isolation check
        other_resp = self.client.post(
            "/api/auth/register/",
            {
                "company_name": "Other Pay Corp",
                "email": "other@otherpay.io",
                "username": "other_pay",
                "password": "Password123!",
                "confirm_password": "Password123!",
            },
            format="json",
        )
        self.assertEqual(other_resp.status_code, 201)
        other_user = User.objects.get(email="other@otherpay.io")
        self.client.force_authenticate(user=other_user)
        iso_salary = self.client.post(
            f"/api/payroll/employees/{self.employee.id}/salary/",
            {"basic_salary": "99999.00", "remarks": "Tamper"},
            format="json",
        )
        self.assertEqual(iso_salary.status_code, 404)
        iso_adj = self.client.post(
            f"/api/payroll/payslips/{payslip.id}/adjust/",
            {
                "adjustment_type": "Earning",
                "title": "Cross tenant",
                "amount": "100.00",
                "reason": "Should 404",
            },
            format="json",
        )
        self.assertEqual(iso_adj.status_code, 404)
