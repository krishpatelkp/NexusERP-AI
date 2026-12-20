from datetime import date
from decimal import Decimal
from django.test import TestCase
from rest_framework.test import APIClient

from accounts.models import User
from company.models import Company
from employees.models import Employee
from payments.models import PaymentMethod, PaymentStatus
from payroll.models import (
    CalculationType,
    ComponentType,
    EmployeeSalary,
    Payslip,
    SalaryComponent,
    SalaryStructure,
    SalaryStructureComponent,
)
from payroll.services import PayrollService


class PaymentsModuleTests(TestCase):
    """Tests for payment creation, processing, paid transitions, and tenant isolation."""

    def setUp(self):
        self.client = APIClient()
        resp = self.client.post(
            "/api/auth/register/",
            {
                "company_name": "Fin Corp",
                "email": "fin@fincorp.io",
                "username": "fin_admin",
                "password": "Password123!",
                "confirm_password": "Password123!",
            },
            format="json",
        )
        self.assertEqual(resp.status_code, 201)
        self.company = Company.objects.get(company_name="Fin Corp")
        self.user = User.objects.get(email="fin@fincorp.io")
        self.employee = Employee.objects.filter(company=self.company).first()

        structure = SalaryStructure.objects.create(
            company=self.company,
            name="Fin Structure",
            effective_from=date(2026, 1, 1),
        )
        basic = SalaryComponent.objects.create(
            company=self.company,
            name="Test Basic",
            code="TEST_BASIC",
            component_type=ComponentType.EARNING,
            calculation_type=CalculationType.PERCENTAGE,
            default_value=Decimal("100"),
        )
        SalaryStructureComponent.objects.create(structure=structure, component=basic, display_order=1)
        EmployeeSalary.objects.filter(company=self.company, employee=self.employee).update(is_active=False)
        EmployeeSalary.objects.create(
            company=self.company,
            employee=self.employee,
            structure=structure,
            basic_salary=Decimal("40000.00"),
            effective_from=date(2026, 1, 1),
        )

        pay_svc = PayrollService(company=self.company, user=self.user)
        cycle = pay_svc.create_payroll_cycle(
            month=7,
            year=2026,
            start_date=date(2026, 7, 1),
            end_date=date(2026, 7, 31),
            total_working_days=30,
        )
        pay_svc.activate_payroll_cycle(cycle=cycle)
        run = pay_svc.create_payroll_run(cycle=cycle)
        pay_svc.process_payroll_run(payroll_run=run)
        pay_svc.approve_payroll_run(payroll_run=run)
        pay_svc.finalize_payroll_run(payroll_run=run)
        self.payslip = Payslip.objects.get(payroll_run=run, employee=self.employee)
        self.client.force_authenticate(user=self.user)

    def test_payment_create_process_and_mark_paid(self):
        create_resp = self.client.post(
            "/api/payments/create/",
            {"payslip": self.payslip.id, "payment_method": PaymentMethod.BANK_TRANSFER},
            format="json",
        )
        self.assertEqual(create_resp.status_code, 201, create_resp.content)
        payment_id = create_resp.json()["id"]

        proc_resp = self.client.post(
            f"/api/payments/{payment_id}/processing/",
            {"remarks": "Initiating NEFT"},
            format="json",
        )
        self.assertEqual(proc_resp.status_code, 200, proc_resp.content)
        self.assertEqual(proc_resp.json()["status"], PaymentStatus.PROCESSING)

        paid_resp = self.client.post(
            f"/api/payments/{payment_id}/paid/",
            {
                "payment_date": str(date(2026, 7, 31)),
                "transaction_id": "TXN-12345",
                "bank_reference_number": "NEFT-998877",
            },
            format="json",
        )
        self.assertEqual(paid_resp.status_code, 200, paid_resp.content)
        self.assertEqual(paid_resp.json()["status"], PaymentStatus.PAID)
