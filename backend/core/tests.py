from datetime import date
from decimal import Decimal
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import get_resolver
from rest_framework.test import APIClient

from accounts.models import User
from company.models import Company
from employees.models import Department, Designation, Employee
from inventory.models import AssetCategory, MaintenanceType, Vendor
from leave_management.models import LeaveType
from leave_management.services import LeaveService
from notifications.models import Notification
from payments.models import PaymentMethod
from payroll.models import (
    CalculationType,
    ComponentType,
    EmployeeSalary,
    Payslip,
    SalaryComponent,
    SalaryStructure,
    SalaryStructureComponent,
)


class AllModulesAPISmokeAndEdgeCaseTests(TestCase):
    """
    Exhaustive API + edge-case sweep across every single /api/* route in config/urls.py.
    Verifies endpoint availability, status codes, CRUD lifecycles, edge cases, and
    cross-tenant isolation, and asserts 100% URL coverage against Django's URL resolver.
    """

    def setUp(self):
        self.client = APIClient()
        self.tested_patterns = set()

        # Tenant A
        reg_a = self._call(
            "post",
            "/api/auth/register/",
            "api/auth/register/",
            {
                "company_name": "Omni API Corp",
                "email": "admin@omniapi.io",
                "username": "omni_admin",
                "password": "Password123!",
                "confirm_password": "Password123!",
                "phone_number": "+919876543210",
            },
        )
        self.assertEqual(reg_a.status_code, 201, reg_a.content)
        self.company_a = Company.objects.get(company_name="Omni API Corp")
        self.user_a = User.objects.get(email="admin@omniapi.io")
        self.emp_a = Employee.objects.filter(company=self.company_a).first()

        # Tenant B (for cross-tenant isolation checks)
        reg_b = self.client.post(
            "/api/auth/register/",
            {
                "company_name": "Rival Corp",
                "email": "admin@rival.io",
                "username": "rival_admin",
                "password": "Password123!",
                "confirm_password": "Password123!",
            },
            format="json",
        )
        self.assertEqual(reg_b.status_code, 201)
        self.company_b = Company.objects.get(company_name="Rival Corp")
        self.emp_b = Employee.objects.filter(company=self.company_b).first()

    def _call(self, method, url, pattern_key, data=None, fmt="json", **kwargs):
        self.tested_patterns.add(pattern_key)
        fn = getattr(self.client, method)
        if fmt:
            return fn(url, data=data, format=fmt, **kwargs)
        return fn(url, data=data, **kwargs)

    def _collect_all_api_patterns(self):
        resolver = get_resolver()
        patterns = set()

        def walk(url_patterns, prefix=""):
            for p in url_patterns:
                if hasattr(p, "url_patterns"):
                    walk(p.url_patterns, prefix + str(p.pattern))
                else:
                    full = prefix + str(p.pattern)
                    if full.startswith("api/"):
                        patterns.add(full)

        walk(resolver.url_patterns)
        return patterns

    def test_every_api_endpoint_and_edge_cases(self):
        # ------------------------------------------------------------------
        # 0. Unauthenticated guard + Docs
        # ------------------------------------------------------------------
        unauth = self.client.get("/api/employees/employees/")
        self.assertEqual(unauth.status_code, 401)

        docs_r = self._call("get", "/api/docs/", "api/docs/", fmt=None)
        self.assertEqual(docs_r.status_code, 200)
        redoc_r = self._call("get", "/api/redoc/", "api/redoc/", fmt=None)
        self.assertEqual(redoc_r.status_code, 200)

        # ------------------------------------------------------------------
        # 1. Accounts APIs (all 9 endpoints)
        # ------------------------------------------------------------------
        login_r = self._call(
            "post",
            "/api/auth/login/",
            "api/auth/login/",
            {"email": "admin@omniapi.io", "password": "Password123!"},
        )
        self.assertEqual(login_r.status_code, 200)
        tokens = login_r.json()["tokens"]

        ref_r = self._call(
            "post",
            "/api/auth/token/refresh/",
            "api/auth/token/refresh/",
            {"refresh": tokens["refresh"]},
        )
        self.assertEqual(ref_r.status_code, 200)

        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {ref_r.json()['access']}")
        me_r = self._call("get", "/api/auth/me/", "api/auth/me/")
        self.assertEqual(me_r.status_code, 200)

        upd_r = self._call(
            "patch",
            "/api/auth/me/update/",
            "api/auth/me/update/",
            {"username": "omni_admin_v2"},
        )
        self.assertEqual(upd_r.status_code, 200)

        chg_r = self._call(
            "post",
            "/api/auth/change-password/",
            "api/auth/change-password/",
            {
                "old_password": "Password123!",
                "new_password": "Password456!",
                "confirm_new_password": "Password456!",
            },
        )
        self.assertEqual(chg_r.status_code, 200)

        fp_r = self._call(
            "post",
            "/api/auth/forgot-password/",
            "api/auth/forgot-password/",
            {"email": "admin@omniapi.io"},
        )
        self.assertEqual(fp_r.status_code, 200)
        # Test reset-password endpoint (invalid token returns 400 safely)
        rp_r = self._call(
            "post",
            "/api/auth/reset-password/",
            "api/auth/reset-password/",
            {
                "token": "invalid-token",
                "new_password": "Password789!",
                "confirm_new_password": "Password789!",
            },
        )
        self.assertEqual(rp_r.status_code, 400)

        # ------------------------------------------------------------------
        # 2. Employees APIs (all 16 endpoints + cross-tenant 404 check)
        # ------------------------------------------------------------------
        dept_r = self._call(
            "post",
            "/api/employees/departments/",
            "api/employees/departments/",
            {"department_name": "QA Dept", "department_code": "QAD"},
        )
        self.assertEqual(dept_r.status_code, 201, dept_r.content)
        dept_id = dept_r.json()["id"]
        self.assertEqual(self._call("get", "/api/employees/departments/", "api/employees/departments/").status_code, 200)
        self.assertEqual(self._call("get", f"/api/employees/departments/{dept_id}/", "api/employees/departments/<int:pk>/").status_code, 200)
        self.assertEqual(self._call("patch", f"/api/employees/departments/{dept_id}/", "api/employees/departments/<int:pk>/", {"department_name": "Quality Assurance"}).status_code, 200)

        desig_r = self._call(
            "post",
            "/api/employees/designations/",
            "api/employees/designations/",
            {"designation_name": "QA Lead", "designation_code": "QAL", "level": 3},
        )
        self.assertEqual(desig_r.status_code, 201, desig_r.content)
        desig_id = desig_r.json()["id"]
        self.assertEqual(self._call("get", "/api/employees/designations/", "api/employees/designations/").status_code, 200)
        self.assertEqual(self._call("get", f"/api/employees/designations/{desig_id}/", "api/employees/designations/<int:pk>/").status_code, 200)

        emp_r = self._call(
            "post",
            "/api/employees/employees/",
            "api/employees/employees/",
            {
                "first_name": "Jane",
                "last_name": "Doe",
                "email": "jane.doe@omniapi.io",
                "phone": "+919811112222",
                "gender": "Female",
                "marital_status": "Single",
                "date_of_birth": "1994-03-10",
                "joining_date": "2026-01-05",
                "department": dept_id,
                "designation": desig_id,
                "employment_type": "Full-Time",
                "basic_salary": "50000.00",
            },
        )
        self.assertEqual(emp_r.status_code, 201, emp_r.content)
        emp_id = emp_r.json()["id"]
        self.assertEqual(self._call("get", "/api/employees/employees/", "api/employees/employees/").status_code, 200)
        self.assertEqual(self._call("get", f"/api/employees/employees/{emp_id}/", "api/employees/employees/<int:pk>/").status_code, 200)
        # Cross-tenant employee detail must return 404
        self.assertEqual(self._call("get", f"/api/employees/employees/{self.emp_b.id}/", "api/employees/employees/<int:pk>/").status_code, 404)

        addr_r = self._call(
            "post",
            "/api/employees/employee-addresses/",
            "api/employees/employee-addresses/",
            {
                "employee": emp_id,
                "address_type": "Current",
                "address_line_1": "123 Tech Park",
                "city": "Bengaluru",
                "state": "Karnataka",
                "country": "India",
                "postal_code": "560001",
            },
        )
        self.assertEqual(addr_r.status_code, 201, addr_r.content)
        addr_id = addr_r.json()["id"]
        self.assertEqual(self._call("get", "/api/employees/employee-addresses/", "api/employees/employee-addresses/").status_code, 200)
        self.assertEqual(self._call("get", f"/api/employees/employee-addresses/{addr_id}/", "api/employees/employee-addresses/<int:pk>/").status_code, 200)

        ec_r = self._call(
            "post",
            "/api/employees/emergency-contacts/",
            "api/employees/emergency-contacts/",
            {
                "employee": emp_id,
                "contact_name": "John Doe",
                "relationship": "Spouse",
                "phone": "+919822223333",
                "is_primary": True,
            },
        )
        self.assertEqual(ec_r.status_code, 201, ec_r.content)
        ec_id = ec_r.json()["id"]
        self.assertEqual(self._call("get", "/api/employees/emergency-contacts/", "api/employees/emergency-contacts/").status_code, 200)
        self.assertEqual(self._call("get", f"/api/employees/emergency-contacts/{ec_id}/", "api/employees/emergency-contacts/<int:pk>/").status_code, 200)

        bank_r = self._call(
            "post",
            "/api/employees/employee-bank-details/",
            "api/employees/employee-bank-details/",
            {
                "employee": emp_id,
                "bank_name": "HDFC Bank",
                "account_holder_name": "Jane Doe",
                "account_number": "123456789012",
                "ifsc_code": "HDFC0001234",
                "branch_name": "Indiranagar",
                "account_type": "Savings",
                "is_primary": True,
            },
        )
        self.assertEqual(bank_r.status_code, 201, bank_r.content)
        bank_id = bank_r.json()["id"]
        self.assertEqual(self._call("get", "/api/employees/employee-bank-details/", "api/employees/employee-bank-details/").status_code, 200)
        self.assertEqual(self._call("get", f"/api/employees/employee-bank-details/{bank_id}/", "api/employees/employee-bank-details/<int:pk>/").status_code, 200)

        doc_file = SimpleUploadedFile("id_card.pdf", b"%PDF-1.4 sample", content_type="application/pdf")
        doc_r = self._call(
            "post",
            "/api/employees/employee-documents/",
            "api/employees/employee-documents/",
            {
                "employee": emp_id,
                "document_type": "PAN",
                "document_name": "PAN Card",
                "file": doc_file,
            },
            fmt="multipart",
        )
        self.assertEqual(doc_r.status_code, 201, doc_r.content)
        doc_id = doc_r.json()["id"]
        self.assertEqual(self._call("get", "/api/employees/employee-documents/", "api/employees/employee-documents/").status_code, 200)
        self.assertEqual(self._call("get", f"/api/employees/employee-documents/{doc_id}/", "api/employees/employee-documents/<int:pk>/").status_code, 200)

        shift_r = self._call(
            "post",
            "/api/employees/shifts/",
            "api/employees/shifts/",
            {
                "shift_name": "Morning Shift",
                "shift_code": "MORN",
                "start_time": "09:00:00",
                "end_time": "18:00:00",
                "grace_minutes": 15,
            },
        )
        self.assertEqual(shift_r.status_code, 201, shift_r.content)
        shift_id = shift_r.json()["id"]
        self.assertEqual(self._call("get", "/api/employees/shifts/", "api/employees/shifts/").status_code, 200)
        self.assertEqual(self._call("get", f"/api/employees/shifts/{shift_id}/", "api/employees/shifts/<int:pk>/").status_code, 200)

        # ------------------------------------------------------------------
        # 3. Attendance APIs (all 9 endpoints)
        # ------------------------------------------------------------------
        hol_r = self._call(
            "post",
            "/api/attendance/holidays/",
            "api/attendance/holidays/",
            {"company": self.company_a.id, "name": "Founders Day", "date": "2026-12-25"},
        )
        self.assertEqual(hol_r.status_code, 201, hol_r.content)
        hol_id = hol_r.json()["id"]
        self.assertEqual(self._call("get", "/api/attendance/holidays/", "api/attendance/holidays/").status_code, 200)
        self.assertEqual(self._call("get", f"/api/attendance/holidays/{hol_id}/", "api/attendance/holidays/<int:pk>/").status_code, 200)

        self.assertEqual(self._call("post", "/api/attendance/check-in/", "api/attendance/check-in/", {"employee": emp_id}).status_code, 200)
        self.assertEqual(self._call("post", "/api/attendance/check-out/", "api/attendance/check-out/", {"employee": emp_id}).status_code, 200)

        self.assertEqual(self._call("get", "/api/attendance/reports/daily/", "api/attendance/reports/daily/").status_code, 200)
        self.assertEqual(self._call("get", f"/api/attendance/reports/employee/?employee_id={emp_id}", "api/attendance/reports/employee/").status_code, 200)
        self.assertEqual(self._call("get", "/api/attendance/reports/employee/", "api/attendance/reports/employee/").status_code, 400)
        self.assertEqual(self._call("get", "/api/attendance/reports/monthly/?month=12&year=2026", "api/attendance/reports/monthly/").status_code, 200)
        self.assertEqual(self._call("get", "/api/attendance/reports/dashboard/", "api/attendance/reports/dashboard/").status_code, 200)
        self.assertEqual(self._call("get", "/api/attendance/reports/exceptions/", "api/attendance/reports/exceptions/").status_code, 200)

        # ------------------------------------------------------------------
        # 4. Leave Management APIs (all 8 endpoints)
        # ------------------------------------------------------------------
        lt_r = self._call("get", "/api/leave/types/", "api/leave/types/")
        self.assertEqual(lt_r.status_code, 200)
        lt_list = lt_r.json() if isinstance(lt_r.json(), list) else lt_r.json()["results"]
        lt_id = lt_list[0]["id"]
        self.assertEqual(self._call("get", "/api/leave/balances/", "api/leave/balances/").status_code, 200)

        lv_apply_1 = self._call(
            "post",
            "/api/leave/requests/apply/",
            "api/leave/requests/apply/",
            {"leave_type": lt_id, "start_date": "2026-10-05", "end_date": "2026-10-06", "reason": "Vacation"},
        )
        self.assertEqual(lv_apply_1.status_code, 201, lv_apply_1.content)
        lv_id_1 = lv_apply_1.json()["leave_request"]["id"]

        self.assertEqual(self._call("get", "/api/leave/requests/", "api/leave/requests/").status_code, 200)
        self.assertEqual(self._call("get", f"/api/leave/requests/{lv_id_1}/", "api/leave/requests/<int:pk>/").status_code, 200)
        self.assertEqual(self._call("post", f"/api/leave/requests/{lv_id_1}/approve/", "api/leave/requests/<int:pk>/approve/", {"approval_reason": "Approved"}).status_code, 200)
        self.assertEqual(self._call("post", f"/api/leave/requests/{lv_id_1}/cancel/", "api/leave/requests/<int:pk>/cancel/", {"remarks": "Cancel approved"}).status_code, 200)

        lv_apply_2 = self._call(
            "post",
            "/api/leave/requests/apply/",
            "api/leave/requests/apply/",
            {"leave_type": lt_id, "start_date": "2026-10-12", "end_date": "2026-10-12", "reason": "Personal"},
        )
        self.assertEqual(lv_apply_2.status_code, 201)
        lv_id_2 = lv_apply_2.json()["leave_request"]["id"]
        self.assertEqual(self._call("post", f"/api/leave/requests/{lv_id_2}/reject/", "api/leave/requests/<int:pk>/reject/", {"approval_reason": "Busy week"}).status_code, 200)

        # ------------------------------------------------------------------
        # 5. Payroll APIs (all 14 endpoints)
        # ------------------------------------------------------------------
        struct = SalaryStructure.objects.create(company=self.company_a, name="Omni Struct", effective_from=date(2026, 1, 1))
        comp = SalaryComponent.objects.create(company=self.company_a, name="Omni Basic", code="OMNI_BASIC", component_type=ComponentType.EARNING, calculation_type=CalculationType.PERCENTAGE, default_value=Decimal("100"))
        SalaryStructureComponent.objects.create(structure=struct, component=comp, display_order=1)
        EmployeeSalary.objects.filter(employee_id=emp_id, company=self.company_a).update(is_active=False)
        EmployeeSalary.objects.create(company=self.company_a, employee_id=emp_id, structure=struct, basic_salary=Decimal("50000.00"), effective_from=date(2026, 1, 1))

        cyc_r = self._call(
            "post",
            "/api/payroll/cycles/",
            "api/payroll/cycles/",
            {"month": 8, "year": 2026, "start_date": "2026-08-01", "end_date": "2026-08-31", "total_working_days": 30},
        )
        self.assertEqual(cyc_r.status_code, 201, cyc_r.content)
        cyc_id = cyc_r.json()["cycle"]["id"]
        self.assertEqual(self._call("get", "/api/payroll/cycles/list/", "api/payroll/cycles/list/").status_code, 200)
        self.assertEqual(self._call("get", f"/api/payroll/cycles/{cyc_id}/", "api/payroll/cycles/<int:pk>/").status_code, 200)
        self.assertEqual(self._call("post", f"/api/payroll/cycles/{cyc_id}/activate/", "api/payroll/cycles/<int:pk>/activate/").status_code, 200)

        sal_rev_r = self._call(
            "post",
            f"/api/payroll/employees/{emp_id}/salary/",
            "api/payroll/employees/<int:pk>/salary/",
            {"basic_salary": "65000.00", "remarks": "Smoke salary revision"},
        )
        self.assertEqual(sal_rev_r.status_code, 200, sal_rev_r.content)

        run_r = self._call("post", f"/api/payroll/cycles/{cyc_id}/runs/", "api/payroll/cycles/<int:pk>/runs/")
        self.assertEqual(run_r.status_code, 201, run_r.content)
        run_id = run_r.json()["payroll_run"]["id"]
        self.assertEqual(self._call("get", f"/api/payroll/cycles/{cyc_id}/runs/list/", "api/payroll/cycles/<int:pk>/runs/list/").status_code, 200)
        self.assertEqual(self._call("get", f"/api/payroll/runs/{run_id}/", "api/payroll/runs/<int:pk>/").status_code, 200)
        self.assertEqual(self._call("post", f"/api/payroll/runs/{run_id}/process/", "api/payroll/runs/<int:pk>/process/").status_code, 200)

        slips_pre = self._call("get", f"/api/payroll/runs/{run_id}/payslips/", "api/payroll/runs/<int:pk>/payslips/")
        self.assertEqual(slips_pre.status_code, 200)
        slip_list_pre = slips_pre.json() if isinstance(slips_pre.json(), list) else slips_pre.json()["results"]
        payslip_id = slip_list_pre[0]["id"]

        adj_r = self._call(
            "post",
            f"/api/payroll/payslips/{payslip_id}/adjust/",
            "api/payroll/payslips/<int:pk>/adjust/",
            {"adjustment_type": "Earning", "title": "Smoke Bonus", "amount": "1500.00", "reason": "API smoke test"},
        )
        self.assertEqual(adj_r.status_code, 201, adj_r.content)
        adj_id = adj_r.json()["adjustment"]["id"]
        self.assertEqual(self._call("delete", f"/api/payroll/adjustments/{adj_id}/", "api/payroll/adjustments/<int:pk>/").status_code, 200)

        self.assertEqual(self._call("post", f"/api/payroll/runs/{run_id}/approve/", "api/payroll/runs/<int:pk>/approve/").status_code, 200)
        self.assertEqual(self._call("post", f"/api/payroll/runs/{run_id}/finalize/", "api/payroll/runs/<int:pk>/finalize/").status_code, 200)
        self.assertEqual(self._call("get", f"/api/payroll/runs/{run_id}/items/", "api/payroll/runs/<int:pk>/items/").status_code, 200)
        slips_r = self._call("get", f"/api/payroll/runs/{run_id}/payslips/", "api/payroll/runs/<int:pk>/payslips/")
        self.assertEqual(slips_r.status_code, 200)
        slip_list = slips_r.json() if isinstance(slips_r.json(), list) else slips_r.json()["results"]
        payslip_id = slip_list[0]["id"]
        self.assertEqual(self._call("get", "/api/payroll/my-payslips/", "api/payroll/my-payslips/").status_code, 200)

        # Second cycle/run to test cancel endpoint
        cyc2_r = self._call("post", "/api/payroll/cycles/", "api/payroll/cycles/", {"month": 9, "year": 2026, "start_date": "2026-09-01", "end_date": "2026-09-30", "total_working_days": 30})
        cyc2_id = cyc2_r.json()["cycle"]["id"]
        self._call("post", f"/api/payroll/cycles/{cyc2_id}/activate/", "api/payroll/cycles/<int:pk>/activate/")
        run2_r = self._call("post", f"/api/payroll/cycles/{cyc2_id}/runs/", "api/payroll/cycles/<int:pk>/runs/")
        run2_id = run2_r.json()["payroll_run"]["id"]
        self.assertEqual(self._call("post", f"/api/payroll/runs/{run2_id}/cancel/", "api/payroll/runs/<int:pk>/cancel/").status_code, 200)

        # ------------------------------------------------------------------
        # 6. Inventory APIs (all 12 endpoints)
        # ------------------------------------------------------------------
        cat = AssetCategory.objects.create(company=self.company_a, name="Monitor")
        Vendor.objects.create(company=self.company_a, name="Dell Direct")
        self.assertEqual(self._call("get", "/api/inventory/categories/", "api/inventory/categories/").status_code, 200)
        self.assertEqual(self._call("get", "/api/inventory/vendors/", "api/inventory/vendors/").status_code, 200)

        asset_r = self._call(
            "post",
            "/api/inventory/assets/create/",
            "api/inventory/assets/create/",
            {"category": cat.id, "asset_tag": "MON-101", "name": "Dell UltraSharp"},
        )
        self.assertEqual(asset_r.status_code, 201, asset_r.content)
        asset_id = asset_r.json()["id"]
        self.assertEqual(self._call("get", "/api/inventory/assets/", "api/inventory/assets/").status_code, 200)
        self.assertEqual(self._call("get", f"/api/inventory/assets/{asset_id}/", "api/inventory/assets/<int:pk>/").status_code, 200)
        self.assertEqual(self._call("post", f"/api/inventory/assets/{asset_id}/assign/", "api/inventory/assets/<int:pk>/assign/", {"employee": emp_id}).status_code, 201)
        self.assertEqual(self._call("get", "/api/inventory/assignments/", "api/inventory/assignments/").status_code, 200)
        self.assertEqual(self._call("post", f"/api/inventory/assets/{asset_id}/return/", "api/inventory/assets/<int:pk>/return/", {"remarks": "OK"}).status_code, 200)

        maint_r = self._call(
            "post",
            f"/api/inventory/assets/{asset_id}/maintenance/schedule/",
            "api/inventory/assets/<int:pk>/maintenance/schedule/",
            {"maintenance_type": MaintenanceType.PREVENTIVE, "description": "Screen calibration"},
        )
        self.assertEqual(maint_r.status_code, 201, maint_r.content)
        maint_id = maint_r.json()["id"]
        self.assertEqual(self._call("get", "/api/inventory/maintenance/", "api/inventory/maintenance/").status_code, 200)
        self.assertEqual(self._call("post", f"/api/inventory/maintenance/{maint_id}/complete/", "api/inventory/maintenance/<int:pk>/complete/", {"outcome_notes": "Done"}).status_code, 200)
        self.assertEqual(self._call("post", f"/api/inventory/assets/{asset_id}/retire/", "api/inventory/assets/<int:pk>/retire/", {"notes": "End of life"}).status_code, 200)

        # ------------------------------------------------------------------
        # 7. Payments APIs (all 7 endpoints)
        # ------------------------------------------------------------------
        pmt_r = self._call(
            "post",
            "/api/payments/create/",
            "api/payments/create/",
            {"payslip": payslip_id, "payment_method": PaymentMethod.BANK_TRANSFER},
        )
        self.assertEqual(pmt_r.status_code, 201, pmt_r.content)
        pmt_id = pmt_r.json()["id"]
        self.assertEqual(self._call("get", "/api/payments/", "api/payments/").status_code, 200)
        self.assertEqual(self._call("get", f"/api/payments/{pmt_id}/", "api/payments/<int:payment_id>/").status_code, 200)
        self.assertEqual(self._call("post", f"/api/payments/{pmt_id}/processing/", "api/payments/<int:payment_id>/processing/", {}).status_code, 200)
        # Mark failed first, then verify cancel on a fresh payment or fail transition
        self.assertEqual(self._call("post", f"/api/payments/{pmt_id}/failed/", "api/payments/<int:payment_id>/failed/", {"failure_reason": "Timeout"}).status_code, 200)

        # Cancel & Paid checks
        pmt2_r = self._call("post", "/api/payments/create/", "api/payments/create/", {"payslip": payslip_id, "payment_method": PaymentMethod.UPI})
        if pmt2_r.status_code == 201:
            pmt2_id = pmt2_r.json()["id"]
            self.assertEqual(self._call("post", f"/api/payments/{pmt2_id}/cancel/", "api/payments/<int:payment_id>/cancel/", {"remarks": "Cancel test"}).status_code, 200)
        else:
            # Verify cancel endpoint rejects invalid state or handles cleanly
            self.assertIn(self._call("post", f"/api/payments/{pmt_id}/cancel/", "api/payments/<int:payment_id>/cancel/", {}).status_code, (200, 400))

        self.assertIn(
            self._call(
                "post",
                f"/api/payments/{pmt_id}/paid/",
                "api/payments/<int:payment_id>/paid/",
                {"payment_date": "2026-08-31", "transaction_id": "TXN-1"},
            ).status_code,
            (200, 400),
        )

        # ------------------------------------------------------------------
        # 8. Reports APIs (all 30 endpoints)
        # ------------------------------------------------------------------
        report_calls = [
            ("/api/reports/employees/summary/", "api/reports/employees/summary/"),
            ("/api/reports/employees/register/", "api/reports/employees/register/"),
            ("/api/reports/employees/department/", "api/reports/employees/department/"),
            ("/api/reports/employees/designation/", "api/reports/employees/designation/"),
            ("/api/reports/employees/status/", "api/reports/employees/status/"),
            ("/api/reports/employees/joinings/", "api/reports/employees/joinings/"),
            ("/api/reports/employees/resignations/", "api/reports/employees/resignations/"),
            ("/api/reports/employees/trend/", "api/reports/employees/trend/"),
            ("/api/reports/attendance/summary/", "api/reports/attendance/summary/"),
            ("/api/reports/attendance/daily/", "api/reports/attendance/daily/"),
            (f"/api/reports/attendance/history/{emp_id}/", "api/reports/attendance/history/<int:employee_id>/"),
            ("/api/reports/attendance/monthly/?month=12&year=2026", "api/reports/attendance/monthly/"),
            ("/api/reports/attendance/department/?month=12&year=2026", "api/reports/attendance/department/"),
            ("/api/reports/attendance/dashboard/", "api/reports/attendance/dashboard/"),
            ("/api/reports/attendance/trend/", "api/reports/attendance/trend/"),
            ("/api/reports/attendance/exceptions/", "api/reports/attendance/exceptions/"),
            ("/api/reports/attendance/top-absentees/", "api/reports/attendance/top-absentees/"),
            ("/api/reports/attendance/best/", "api/reports/attendance/best/"),
            ("/api/reports/leave/summary/", "api/reports/leave/summary/"),
            ("/api/reports/leave/balance/", "api/reports/leave/balance/"),
            ("/api/reports/leave/history/", "api/reports/leave/history/"),
            ("/api/reports/leave/department/", "api/reports/leave/department/"),
            ("/api/reports/leave/trend/", "api/reports/leave/trend/"),
            ("/api/reports/payroll/summary/", "api/reports/payroll/summary/"),
            ("/api/reports/payroll/register/?month=8&year=2026", "api/reports/payroll/register/"),
            ("/api/reports/payroll/department-cost/?month=8&year=2026", "api/reports/payroll/department-cost/"),
            ("/api/reports/payroll/trend/", "api/reports/payroll/trend/"),
            ("/api/reports/payroll/highest-earners/", "api/reports/payroll/highest-earners/"),
            ("/api/reports/inventory/summary/", "api/reports/inventory/summary/"),
            ("/api/reports/inventory/assets/", "api/reports/inventory/assets/"),
            ("/api/reports/inventory/assigned/", "api/reports/inventory/assigned/"),
            ("/api/reports/inventory/maintenance/", "api/reports/inventory/maintenance/"),
            ("/api/reports/inventory/retired/", "api/reports/inventory/retired/"),
            ("/api/reports/inventory/maintenance-trend/?year=2026", "api/reports/inventory/maintenance-trend/"),
            ("/api/reports/inventory/most-maintained/", "api/reports/inventory/most-maintained/"),
            ("/api/reports/inventory/vendors/", "api/reports/inventory/vendors/"),
            ("/api/reports/payments/summary/", "api/reports/payments/summary/"),
            ("/api/reports/payments/register/", "api/reports/payments/register/"),
            ("/api/reports/payments/pending/", "api/reports/payments/pending/"),
            ("/api/reports/payments/failed/", "api/reports/payments/failed/"),
            ("/api/reports/payments/trend/", "api/reports/payments/trend/"),
        ]
        for url, key in report_calls:
            r = self._call("get", url, key)
            self.assertEqual(r.status_code, 200, f"{url} -> {r.status_code}: {r.content}")

        # ------------------------------------------------------------------
        # 9. Data Exchange APIs (all 6 endpoints)
        # ------------------------------------------------------------------
        csv_bytes = (
            b"first_name,last_name,email,phone,gender,marital_status,date_of_birth,joining_date,employment_type,department,designation,basic_salary\n"
            b"Sam,Smith,sam.smith@omniapi.io,+919833334444,Male,Single,1993-02-02,2026-02-01,Full-Time,Quality Assurance,QA Lead,50000\n"
        )
        prev1 = self._call(
            "post",
            "/api/data-exchange/import/preview/",
            "api/data-exchange/import/preview/",
            {"module": "employees", "file": SimpleUploadedFile("emp1.csv", csv_bytes, content_type="text/csv")},
            fmt="multipart",
        )
        self.assertEqual(prev1.status_code, 200, prev1.content)
        log_id_1 = prev1.json()["log_id"]
        conf_r = self._call("post", "/api/data-exchange/import/confirm/", "api/data-exchange/import/confirm/", {"log_id": log_id_1})
        self.assertEqual(conf_r.status_code, 200, conf_r.content)

        prev2 = self._call(
            "post",
            "/api/data-exchange/import/preview/",
            "api/data-exchange/import/preview/",
            {"module": "employees", "file": SimpleUploadedFile("emp2.csv", csv_bytes, content_type="text/csv")},
            fmt="multipart",
        )
        self.assertEqual(prev2.status_code, 200)
        log_id_2 = prev2.json()["log_id"]
        self.assertEqual(self._call("post", f"/api/data-exchange/import/cancel/{log_id_2}/", "api/data-exchange/import/cancel/<int:log_id>/").status_code, 200)
        self.assertEqual(self._call("get", "/api/data-exchange/import/template/employees/", "api/data-exchange/import/template/<str:module>/").status_code, 200)
        self.assertEqual(self._call("get", "/api/data-exchange/import/history/", "api/data-exchange/import/history/").status_code, 200)
        self.assertEqual(self._call("get", "/api/data-exchange/export/?module=employees&format=csv", "api/data-exchange/export/").status_code, 200)

        # ------------------------------------------------------------------
        # 10. AI APIs (all 2 endpoints)
        # ------------------------------------------------------------------
        self.assertEqual(self._call("get", "/api/ai/health/", "api/ai/health/").status_code, 200)
        self.assertEqual(self._call("post", "/api/ai/chat/", "api/ai/chat/", {"question": "How many employees are active?"}).status_code, 200)

        # ------------------------------------------------------------------
        # 11. Notifications APIs (all 4 endpoints)
        # ------------------------------------------------------------------
        notif = Notification.objects.create(company=self.company_a, recipient=self.user_a, title="Audit", message="Test notification")
        self.assertEqual(self._call("get", "/api/notifications/", "api/notifications/").status_code, 200)
        self.assertEqual(self._call("get", "/api/notifications/unread-count/", "api/notifications/unread-count/").status_code, 200)
        self.assertEqual(self._call("patch", f"/api/notifications/{notif.id}/read/", "api/notifications/<int:pk>/read/").status_code, 200)
        self.assertEqual(self._call("post", "/api/notifications/mark-all-read/", "api/notifications/mark-all-read/").status_code, 200)

        # ------------------------------------------------------------------
        # 1b. Roles, Permissions & Workspace Users APIs (4 routes)
        # ------------------------------------------------------------------
        self.assertEqual(self._call("get", "/api/auth/permissions/", "api/auth/permissions/").status_code, 200)
        roles_r = self._call("get", "/api/auth/roles/", "api/auth/roles/")
        self.assertEqual(roles_r.status_code, 200)
        custom_role_r = self._call(
            "post",
            "/api/auth/roles/",
            "api/auth/roles/",
            {
                "role_name": "Temp Role",
                "role_code": "TEMP_ROLE",
                "permission_codes": ["employee.view"],
            },
        )
        self.assertEqual(custom_role_r.status_code, 201, custom_role_r.content)
        custom_role_id = custom_role_r.json()["id"]
        self.assertEqual(self._call("get", f"/api/auth/roles/{custom_role_id}/", "api/auth/roles/<int:pk>/").status_code, 200)
        self.assertEqual(self._call("patch", f"/api/auth/roles/{custom_role_id}/", "api/auth/roles/<int:pk>/", {"role_name": "Temp Role Updated"}).status_code, 200)
        self.assertEqual(self._call("delete", f"/api/auth/roles/{custom_role_id}/", "api/auth/roles/<int:pk>/").status_code, 200)

        emp_role_id = next(r["id"] for r in roles_r.json() if r["role_code"] == "EMPLOYEE")
        usr_create_r = self._call(
            "post",
            "/api/auth/users/",
            "api/auth/users/",
            {
                "email": "tempuser@omniapi.io",
                "username": "temp_user_omni",
                "password": "Password123!",
                "role": emp_role_id,
            },
        )
        self.assertEqual(usr_create_r.status_code, 201, usr_create_r.content)
        self.assertEqual(self._call("get", "/api/auth/users/", "api/auth/users/").status_code, 200)

        # ------------------------------------------------------------------
        # 12. Logout & verify refresh token blacklisting
        # ------------------------------------------------------------------
        logout_r = self._call("post", "/api/auth/logout/", "api/auth/logout/", {"refresh": tokens["refresh"]})
        self.assertEqual(logout_r.status_code, 200, logout_r.content)
        blacklisted_r = self.client.post("/api/auth/token/refresh/", {"refresh": tokens["refresh"]}, format="json")
        self.assertEqual(blacklisted_r.status_code, 401)

        # ------------------------------------------------------------------
        # 13. Assert 100% of /api/* routes were exercised
        # ------------------------------------------------------------------
        all_api_patterns = self._collect_all_api_patterns()
        untested = all_api_patterns - self.tested_patterns
        self.assertEqual(untested, set(), f"Untested API patterns remain: {sorted(untested)}")


class MultiRoleAndCrossModuleDependencyTests(TestCase):
    """
    Tests Admin, HR, Manager, Employee, and Custom Role permissions alongside
    end-to-end cross-module dependencies:
      Employee Onboarding -> Shift + LeaveBalances + EmployeeSalary
      -> Attendance + Unpaid Leave -> Manager Approval -> Notifications
      -> HR Payroll Cycle/Run (with LOP) -> Payslip -> Payment -> Asset Assignment -> Reports.
    """

    def setUp(self):
        self.client = APIClient()
        reg = self.client.post(
            "/api/auth/register/",
            {
                "company_name": "Dep Matrix Corp",
                "email": "ceo@depmatrix.io",
                "username": "dep_ceo",
                "password": "Password123!",
                "confirm_password": "Password123!",
            },
            format="json",
        )
        self.assertEqual(reg.status_code, 201, reg.content)
        self.company = Company.objects.get(company_name="Dep Matrix Corp")
        self.ceo = User.objects.get(email="ceo@depmatrix.io")
        self.client.force_authenticate(user=self.ceo)

        roles = {r["role_code"]: r["id"] for r in self.client.get("/api/auth/roles/").json()}
        self.assertTrue({"ADMIN", "HR", "MANAGER", "EMPLOYEE"}.issubset(roles.keys()))

        dept = Department.objects.filter(company=self.company).first()
        desig = Designation.objects.filter(company=self.company).first()

        # Onboard 3 employees via API (must auto-create Shift, LeaveBalances, EmployeeSalary!)
        def onboard(first, last, email, salary):
            r = self.client.post(
                "/api/employees/employees/",
                {
                    "first_name": first,
                    "last_name": last,
                    "email": email,
                    "phone": "+919800001111",
                    "gender": "Female",
                    "marital_status": "Single",
                    "date_of_birth": "1994-05-05",
                    "joining_date": "2026-01-01",
                    "department": dept.id,
                    "designation": desig.id,
                    "employment_type": "Full-Time",
                    "basic_salary": str(salary),
                },
                format="json",
            )
            self.assertEqual(r.status_code, 201, r.content)
            return r.json()["id"]

        self.hr_emp_id = onboard("Hannah", "HR", "hannah@depmatrix.io", "60000.00")
        self.mgr_emp_id = onboard("Mike", "Mgr", "mike@depmatrix.io", "70000.00")
        self.staff_emp_id = onboard("Eva", "Staff", "eva@depmatrix.io", "30000.00")

        # Create HR, Manager, Employee, and Custom-Role users
        self.hr_user = self._create_user("hannah@depmatrix.io", "hr_hannah", roles["HR"], self.hr_emp_id)
        self.mgr_user = self._create_user("mike@depmatrix.io", "mgr_mike", roles["MANAGER"], self.mgr_emp_id)
        self.emp_user = self._create_user("eva@depmatrix.io", "emp_eva", roles["EMPLOYEE"], self.staff_emp_id)

        custom_role = self.client.post(
            "/api/auth/roles/",
            {
                "role_name": "Payroll Auditor",
                "role_code": "PAYROLL_AUDITOR",
                "permission_codes": ["payroll.view", "payroll.generate", "payroll.approve", "reports.view"],
            },
            format="json",
        )
        self.assertEqual(custom_role.status_code, 201, custom_role.content)
        self.auditor_user = self._create_user("auditor@depmatrix.io", "auditor1", custom_role.json()["id"], None)

    def _create_user(self, email, username, role_id, emp_id):
        payload = {
            "email": email,
            "username": username,
            "password": "Password123!",
            "role": role_id,
        }
        if emp_id is not None:
            payload["employee_id"] = emp_id
        r = self.client.post("/api/auth/users/", payload, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        return User.objects.get(email=email)

    def test_roles_permissions_and_cross_module_workflow(self):
        # 1. Verify /api/auth/me/ returns scoped permissions per role
        self.client.force_authenticate(user=self.auditor_user)
        me_aud = self.client.get("/api/auth/me/").json()
        self.assertEqual(set(me_aud["permissions"]), {"payroll.view", "payroll.generate", "payroll.approve", "reports.view"})
        # Custom role allowed payroll/reports, blocked from employee creation and role management
        self.assertEqual(self.client.get("/api/reports/payroll/summary/").status_code, 200)
        self.assertEqual(self.client.get("/api/employees/employees/").status_code, 403)
        self.assertEqual(self.client.post("/api/auth/roles/", {"role_name": "X", "role_code": "X"}, format="json").status_code, 403)

        # 2. Employee role: self-service works, management actions return 403
        self.client.force_authenticate(user=self.emp_user)
        self.assertEqual(self.client.post("/api/attendance/check-in/", {}, format="json").status_code, 200)
        self.assertEqual(self.client.get("/api/employees/employees/").status_code, 403)
        self.assertEqual(self.client.post("/api/payroll/cycles/", {"month": 10, "year": 2026, "start_date": "2026-10-01", "end_date": "2026-10-31", "total_working_days": 30}, format="json").status_code, 403)
        self.assertEqual(self.client.get("/api/reports/payroll/summary/").status_code, 403)
        self.assertEqual(self.client.get("/api/payments/").status_code, 403)

        # Employee applies for 3 days of Unpaid Leave (LOP)
        unpaid_lt, _ = LeaveType.objects.get_or_create(
            company=self.company,
            leave_code="LOP",
            defaults={
                "leave_name": "Unpaid LOP",
                "max_days_per_year": 30,
                "max_consecutive_days": 30,
                "is_paid": False,
            },
        )
        lv_resp = self.client.post(
            "/api/leave/requests/apply/",
            {"leave_type": unpaid_lt.id, "start_date": "2026-11-05", "end_date": "2026-11-07", "reason": "Personal unpaid"},
            format="json",
        )
        self.assertEqual(lv_resp.status_code, 201, lv_resp.content)
        lv_id = lv_resp.json()["leave_request"]["id"]

        # Employee CANNOT self-approve leave
        self.assertEqual(self.client.post(f"/api/leave/requests/{lv_id}/approve/", {"approval_reason": "Self"}, format="json").status_code, 403)

        # 3. Manager role: can view employees, cannot create roles/payroll, CAN approve employee's leave (and cannot self-approve)
        self.client.force_authenticate(user=self.mgr_user)
        self.assertEqual(self.client.get("/api/employees/employees/").status_code, 200)
        self.assertEqual(self.client.post("/api/payroll/cycles/", {"month": 11, "year": 2026, "start_date": "2026-11-01", "end_date": "2026-11-30", "total_working_days": 30}, format="json").status_code, 403)

        # Manager receives leave notification and approves employee's leave
        mgr_notifs = self.client.get("/api/notifications/?unread_only=true").json()
        self.assertTrue(any(n["notification_type"] == "LEAVE_REQUEST" for n in mgr_notifs))
        app_resp = self.client.post(f"/api/leave/requests/{lv_id}/approve/", {"approval_reason": "Approved by manager"}, format="json")
        self.assertEqual(app_resp.status_code, 200, app_resp.content)

        # Manager applies for own leave and CANNOT self-approve
        mgr_lv = self.client.post(
            "/api/leave/requests/apply/",
            {"leave_type": unpaid_lt.id, "start_date": "2026-11-20", "end_date": "2026-11-20", "reason": "Own leave"},
            format="json",
        )
        self.assertEqual(mgr_lv.status_code, 201)
        mgr_lv_id = mgr_lv.json()["leave_request"]["id"]
        self.assertEqual(self.client.post(f"/api/leave/requests/{mgr_lv_id}/approve/", {"approval_reason": "Self"}, format="json").status_code, 403)

        # 4. HR role: runs Payroll (automatically picks up onboarded EmployeeSalary + Eva's 3-day LOP!), payslip -> payment -> asset assignment
        self.client.force_authenticate(user=self.hr_user)
        self.assertEqual(self.client.post("/api/auth/roles/", {"role_name": "Nope", "role_code": "NOPE"}, format="json").status_code, 403)

        cyc = self.client.post(
            "/api/payroll/cycles/",
            {"month": 11, "year": 2026, "start_date": "2026-11-01", "end_date": "2026-11-30", "total_working_days": 30},
            format="json",
        )
        self.assertEqual(cyc.status_code, 201, cyc.content)
        cyc_id = cyc.json()["cycle"]["id"]
        self.assertEqual(self.client.post(f"/api/payroll/cycles/{cyc_id}/activate/", {}, format="json").status_code, 200)
        run = self.client.post(f"/api/payroll/cycles/{cyc_id}/runs/", {}, format="json")
        self.assertEqual(run.status_code, 201)
        run_id = run.json()["payroll_run"]["id"]
        proc = self.client.post(f"/api/payroll/runs/{run_id}/process/", {}, format="json")
        self.assertEqual(proc.status_code, 200, proc.content)
        self.assertEqual(proc.json()["payroll_run"]["total_employees"], 4)  # CEO + HR + Manager + Employee
        self.assertEqual(self.client.post(f"/api/payroll/runs/{run_id}/approve/", {}, format="json").status_code, 200)
        self.assertEqual(self.client.post(f"/api/payroll/runs/{run_id}/finalize/", {}, format="json").status_code, 200)

        slips = self.client.get(f"/api/payroll/runs/{run_id}/payslips/").json()["results"]
        eva_slip = next(s for s in slips if s["employee_name"] == "Eva Staff")
        self.assertEqual(Decimal(str(eva_slip["loss_of_pay_days"])), Decimal("3.0"))

        # Payment created from Eva's payslip
        pmt = self.client.post("/api/payments/create/", {"payslip": eva_slip["id"], "payment_method": PaymentMethod.BANK_TRANSFER}, format="json")
        self.assertEqual(pmt.status_code, 201, pmt.content)
        pmt_id = pmt.json()["id"]
        self.assertEqual(self.client.post(f"/api/payments/{pmt_id}/processing/", {}, format="json").status_code, 200)
        self.assertEqual(self.client.post(f"/api/payments/{pmt_id}/paid/", {"payment_date": "2026-11-30", "transaction_id": "TXN-DEP-1"}, format="json").status_code, 200)

        # Asset created and assigned to Eva; another unassigned asset stays hidden from Eva
        cat = AssetCategory.objects.filter(company=self.company).first()
        a1 = self.client.post("/api/inventory/assets/create/", {"category": cat.id, "asset_tag": "EVA-LAP", "name": "Eva Laptop"}, format="json").json()
        self.client.post("/api/inventory/assets/create/", {"category": cat.id, "asset_tag": "SPARE-LAP", "name": "Spare Laptop"}, format="json")
        self.assertEqual(self.client.post(f"/api/inventory/assets/{a1['id']}/assign/", {"employee": self.staff_emp_id}, format="json").status_code, 201)

        # 5. Employee sees her own Payslip, her own Asset only, and Notifications for Leave + Payslip + Asset
        self.client.force_authenticate(user=self.emp_user)
        slips_r = self.client.get("/api/payroll/my-payslips/")
        self.assertEqual(slips_r.status_code, 200, slips_r.content)
        slips_json = slips_r.json()
        my_slips = slips_json if isinstance(slips_json, list) else slips_json["results"]
        self.assertEqual(len(my_slips), 1)
        assets_r = self.client.get("/api/inventory/assets/")
        self.assertEqual(assets_r.status_code, 200, assets_r.content)
        assets_json = assets_r.json()
        my_assets = assets_json if isinstance(assets_json, list) else assets_json["results"]
        self.assertEqual(len(my_assets), 1)
        self.assertEqual(my_assets[0]["asset_tag"], "EVA-LAP")
        emp_notifs = self.client.get("/api/notifications/").json()
        notif_types = {n["notification_type"] for n in emp_notifs}
        self.assertTrue({"LEAVE_APPROVAL", "PAYROLL_PROCESSED", "ASSET_ASSIGNED"}.issubset(notif_types))


class MultiCompanyIsolationAndPrivacyTests(TestCase):
    """Comprehensive cross-company isolation tests across every backend module + intra-company privacy checks."""

    def setUp(self):
        self.client = APIClient()

        # Company A
        self.client.post(
            "/api/auth/register/",
            {
                "company_name": "Tenant Alpha Ltd",
                "email": "admin@talpha.io",
                "username": "talpha_admin",
                "password": "Password123!",
                "confirm_password": "Password123!",
            },
            format="json",
        )
        self.user_a = User.objects.get(email="admin@talpha.io")
        self.company_a = self.user_a.company

        # Company B
        self.client.post(
            "/api/auth/register/",
            {
                "company_name": "Tenant Beta Ltd",
                "email": "admin@tbeta.io",
                "username": "tbeta_admin",
                "password": "Password123!",
                "confirm_password": "Password123!",
            },
            format="json",
        )
        self.user_b = User.objects.get(email="admin@tbeta.io")
        self.company_b = self.user_b.company

    def test_cross_company_isolation_across_all_modules(self):
        from accounts.models import Role
        from employees.models import Shift
        from payroll.models import PayrollCycle, PayrollRun, Payslip

        # 1. Seed Company A data across all modules
        self.client.force_authenticate(user=self.user_a)
        dept_a = self.client.post("/api/employees/departments/", {"department_name": "Alpha R&D", "department_code": "ARD"}, format="json").json()
        desig_a = self.client.post("/api/employees/designations/", {"designation_name": "Alpha Architect", "designation_code": "AA"}, format="json").json()
        emp_role_a = Role.objects.get(company=self.company_a, role_code="EMPLOYEE")
        u_emp_a1 = User.objects.create_user(email="a1@talpha.io", username="a1_staff", password="Password123!", company=self.company_a, role=emp_role_a)
        u_emp_a2 = User.objects.create_user(email="a2@talpha.io", username="a2_staff", password="Password123!", company=self.company_a, role=emp_role_a)

        emp_a1_r = self.client.post(
            "/api/employees/employees/",
            {
                "user_account": u_emp_a1.id,
                "first_name": "Alpha",
                "last_name": "One",
                "email": "a1@talpha.io",
                "phone": "+919877770001",
                "gender": "Male",
                "marital_status": "Single",
                "date_of_birth": "1994-01-01",
                "joining_date": "2026-01-01",
                "department": dept_a["id"],
                "designation": desig_a["id"],
                "basic_salary": "60000.00",
            },
            format="json",
        )
        self.assertEqual(emp_a1_r.status_code, 201, emp_a1_r.content)
        emp_a1_id = emp_a1_r.json()["id"]

        emp_a2_r = self.client.post(
            "/api/employees/employees/",
            {
                "user_account": u_emp_a2.id,
                "first_name": "Alpha",
                "last_name": "Two",
                "email": "a2@talpha.io",
                "phone": "+919877770002",
                "gender": "Female",
                "marital_status": "Single",
                "date_of_birth": "1995-01-01",
                "joining_date": "2026-01-01",
                "department": dept_a["id"],
                "designation": desig_a["id"],
                "basic_salary": "55000.00",
            },
            format="json",
        )
        self.assertEqual(emp_a2_r.status_code, 201)
        emp_a2_id = emp_a2_r.json()["id"]

        hol_a_r = self.client.post("/api/attendance/holidays/", {"company": self.company_a.id, "name": "Alpha Secret Holiday", "date": "2026-12-28"}, format="json")
        self.assertEqual(hol_a_r.status_code, 201, hol_a_r.content)
        hol_a = hol_a_r.json()
        self.assertEqual(self.client.post("/api/attendance/check-in/", {"employee": emp_a1_id}, format="json").status_code, 200)
        self.assertEqual(self.client.post("/api/attendance/check-in/", {"employee": emp_a2_id}, format="json").status_code, 200)

        lt_a = LeaveType.objects.create(company=self.company_a, leave_name="Alpha Special Leave", leave_code="ASL", max_days_per_year=10, max_consecutive_days=5)
        self.client.force_authenticate(user=u_emp_a1)
        lv_a = self.client.post("/api/leave/requests/apply/", {"leave_type": lt_a.id, "start_date": "2026-12-29", "end_date": "2026-12-29", "reason": "Alpha leave"}, format="json").json()
        lv_a_id = lv_a["leave_request"]["id"]

        # Intra-company privacy: Alpha employee 1 cannot read Alpha employee 2's attendance reports
        self.assertEqual(self.client.get(f"/api/attendance/reports/employee/?employee_id={emp_a2_id}").status_code, 403)
        self.assertEqual(self.client.get("/api/attendance/reports/monthly/?month=12&year=2026").status_code, 403)
        self.assertEqual(self.client.get("/api/attendance/reports/dashboard/").status_code, 403)
        self.assertEqual(self.client.get("/api/attendance/reports/exceptions/").status_code, 403)
        daily_self = self.client.get("/api/attendance/reports/daily/").json()
        daily_rows = daily_self if isinstance(daily_self, list) else daily_self.get("results", [])
        self.assertEqual(len(daily_rows), 1)
        self.assertEqual(daily_rows[0]["employee_name"], "Alpha One")

        self.client.force_authenticate(user=self.user_a)
        cyc_a = self.client.post("/api/payroll/cycles/", {"month": 7, "year": 2026, "start_date": "2026-07-01", "end_date": "2026-07-31", "total_working_days": 30}, format="json").json()["cycle"]
        self.client.post(f"/api/payroll/cycles/{cyc_a['id']}/activate/", {}, format="json")
        run_a = self.client.post(f"/api/payroll/cycles/{cyc_a['id']}/runs/", {}, format="json").json()["payroll_run"]
        self.client.post(f"/api/payroll/runs/{run_a['id']}/process/", {}, format="json")
        self.client.post(f"/api/payroll/runs/{run_a['id']}/approve/", {}, format="json")
        self.client.post(f"/api/payroll/runs/{run_a['id']}/finalize/", {}, format="json")
        slip_a_id = Payslip.objects.filter(company=self.company_a).first().id
        pmt_a = self.client.post("/api/payments/create/", {"payslip": slip_a_id, "payment_method": PaymentMethod.BANK_TRANSFER}, format="json").json()

        cat_a = AssetCategory.objects.create(company=self.company_a, name="AlphaGear")
        asset_a = self.client.post("/api/inventory/assets/create/", {"category": cat_a.id, "asset_tag": "ALPH-01", "name": "Alpha MacBook"}, format="json").json()
        notif_a = Notification.objects.create(company=self.company_a, recipient=self.user_a, title="Alpha Secret Notif", message="Secret")
        role_a = self.client.post("/api/auth/roles/", {"role_name": "Alpha Custom", "role_code": "ALPHA_C"}, format="json").json()

        # 2. Authenticate as Company B Admin and verify ZERO access / leakage across all modules
        self.client.force_authenticate(user=self.user_b)

        # Employees & HR
        self.assertNotIn("Alpha One", self.client.get("/api/employees/employees/").content.decode())
        self.assertEqual(self.client.get(f"/api/employees/employees/{emp_a1_id}/").status_code, 404)
        self.assertEqual(self.client.get(f"/api/employees/departments/{dept_a['id']}/").status_code, 404)
        self.assertEqual(self.client.get(f"/api/employees/designations/{desig_a['id']}/").status_code, 404)
        # Company B cannot assign company=company_a.id; read_only company forces creation strictly in Company B
        cross_emp = self.client.post(
            "/api/employees/employees/",
            {
                "company": self.company_a.id,
                "first_name": "Cross",
                "last_name": "Inject",
                "email": "cross@tbeta.io",
                "phone": "+919877779999",
                "gender": "Male",
                "marital_status": "Single",
                "date_of_birth": "1995-05-05",
                "joining_date": "2026-05-05",
            },
            format="json",
        )
        self.assertEqual(cross_emp.status_code, 201)
        self.assertEqual(cross_emp.json()["company"], self.company_b.id)
        self.assertFalse(Employee.objects.filter(company=self.company_a, email="cross@tbeta.io").exists())

        # Attendance
        self.assertEqual(self.client.get(f"/api/attendance/holidays/{hol_a['id']}/").status_code, 404)
        self.assertEqual(self.client.post("/api/attendance/holidays/", {"company": self.company_a.id, "name": "Cross Hol", "date": "2026-12-31"}, format="json").status_code, 400)
        self.assertNotIn("Alpha One", self.client.get("/api/attendance/reports/daily/").content.decode())
        self.assertNotIn("Alpha One", self.client.get(f"/api/attendance/reports/employee/?employee_id={emp_a1_id}").content.decode())
        self.assertNotIn("Alpha One", self.client.get(f"/api/reports/attendance/history/{emp_a1_id}/").content.decode())
        self.assertEqual(self.client.post("/api/attendance/check-in/", {"employee": emp_a1_id}, format="json").status_code, 400)

        # Leave Management
        self.assertNotIn("Alpha Leave", self.client.get("/api/leave/requests/").content.decode())
        self.assertNotIn("Alpha Special Leave", self.client.get("/api/leave/types/").content.decode())
        self.assertEqual(self.client.get(f"/api/leave/requests/{lv_a_id}/").status_code, 404)
        self.assertEqual(self.client.post(f"/api/leave/requests/{lv_a_id}/approve/", {}, format="json").status_code, 404)
        self.assertEqual(self.client.post(f"/api/leave/requests/{lv_a_id}/reject/", {"approval_reason": "X"}, format="json").status_code, 404)
        self.assertEqual(self.client.post(f"/api/leave/requests/{lv_a_id}/cancel/", {}, format="json").status_code, 404)
        self.assertEqual(
            self.client.post(
                "/api/leave/requests/apply/",
                {"leave_type": lt_a.id, "start_date": "2026-12-30", "end_date": "2026-12-30", "reason": "Cross tenant LT"},
                format="json",
            ).status_code,
            400,
        )

        # Payroll & Payments
        self.assertEqual(self.client.get(f"/api/payroll/cycles/{cyc_a['id']}/").status_code, 404)
        self.assertEqual(self.client.get(f"/api/payroll/runs/{run_a['id']}/").status_code, 404)
        self.assertEqual(self.client.post(f"/api/payroll/runs/{run_a['id']}/process/", {}, format="json").status_code, 404)
        self.assertEqual(self.client.get(f"/api/payments/{pmt_a['id']}/").status_code, 404)
        self.assertNotEqual(
            self.client.post("/api/payments/create/", {"payslip": slip_a_id, "payment_method": PaymentMethod.BANK_TRANSFER}, format="json").status_code,
            201,
        )

        # Inventory (cross-tenant asset lookup & cross-tenant category/employee FK injection)
        self.assertEqual(self.client.get(f"/api/inventory/assets/{asset_a['id']}/").status_code, 404)
        self.assertEqual(
            self.client.post("/api/inventory/assets/create/", {"category": cat_a.id, "asset_tag": "BETA-X", "name": "Bad Cat"}, format="json").status_code,
            400,
        )
        cat_b = AssetCategory.objects.create(company=self.company_b, name="BetaGear")
        asset_b = self.client.post("/api/inventory/assets/create/", {"category": cat_b.id, "asset_tag": "BETA-01", "name": "Beta Laptop"}, format="json").json()
        self.assertEqual(
            self.client.post(f"/api/inventory/assets/{asset_b['id']}/assign/", {"employee": emp_a1_id}, format="json").status_code,
            400,
        )

        # Reports, Notifications, Roles & Users
        self.assertEqual(self.client.get("/api/reports/employees/summary/").json()["total"], 2)  # Only Company B founder + cross_emp
        self.assertEqual(self.client.get("/api/reports/payroll/summary/").json()["total_payslips"], 0)
        self.assertEqual(self.client.get("/api/reports/payments/summary/").json()["total_payments"], 0)
        self.assertNotIn("Alpha Secret Notif", self.client.get("/api/notifications/").content.decode())
        self.assertEqual(self.client.patch(f"/api/notifications/{notif_a.id}/read/", {}, format="json").status_code, 404)
        self.assertEqual(self.client.get(f"/api/auth/roles/{role_a['id']}/").status_code, 404)
        self.assertNotIn("a1@talpha.io", self.client.get("/api/auth/users/").content.decode())


class DynamicRolePermissionLifecycleTests(TestCase):
    """
    Verifies end-to-end dynamic RBAC for existing roles (MANAGER, HR, EMPLOYEE)
    and upcoming custom roles across Employees, Attendance, Leave, Payroll,
    Inventory, Payments, Reports, and AI:
      - Without permission -> 403 and absent from /api/auth/me/ permissions
      - After granting permission -> immediately allowed and present in /api/auth/me/
      - After revoking permission -> immediately blocked (even if role_code == MANAGER)
    """

    def setUp(self):
        self.client = APIClient()
        resp = self.client.post(
            "/api/auth/register/",
            {
                "company_name": "DynRBAC Corp",
                "email": "admin@dynrbac.io",
                "username": "dyn_admin",
                "password": "Password123!",
                "confirm_password": "Password123!",
            },
            format="json",
        )
        self.assertEqual(resp.status_code, 201)
        self.company = Company.objects.get(company_name="DynRBAC Corp")
        self.admin_user = User.objects.get(email="admin@dynrbac.io")
        self.client.force_authenticate(user=self.admin_user)

        self.dept = Department.objects.filter(company=self.company).first()
        self.desig = Designation.objects.filter(company=self.company).first()
        self.roles = {r["role_code"]: r for r in self.client.get("/api/auth/roles/").json()}

        # Manager user linked to an employee profile
        self.mgr_emp = Employee.objects.create(
            company=self.company,
            first_name="Maya",
            last_name="Manager",
            email="maya@dynrbac.io",
            phone="+919800112233",
            gender="Female",
            marital_status="Single",
            date_of_birth="1992-01-01",
            department=self.dept,
            designation=self.desig,
            joining_date="2026-01-01",
        )
        self.client.post(
            "/api/auth/users/",
            {
                "email": "maya@dynrbac.io",
                "username": "maya_mgr",
                "password": "Password123!",
                "role": self.roles["MANAGER"]["id"],
                "employee_id": self.mgr_emp.id,
            },
            format="json",
        )
        self.mgr_user = User.objects.get(email="maya@dynrbac.io")

        # Staff user with an extra employee record & leave request for visibility tests
        self.staff_emp = Employee.objects.create(
            company=self.company,
            first_name="Sam",
            last_name="Staff",
            email="sam@dynrbac.io",
            phone="+919800112244",
            gender="Male",
            marital_status="Single",
            date_of_birth="1994-01-01",
            department=self.dept,
            designation=self.desig,
            joining_date="2026-01-01",
        )
        lt = LeaveType.objects.filter(company=self.company, is_active=True).first()
        self.staff_leave = LeaveService(employee=self.staff_emp).apply_leave(
            leave_type=lt,
            start_date=date(2026, 12, 10),
            end_date=date(2026, 12, 10),
            reason="Sam leave",
        )

    def _emp_payload(self, email):
        return {
            "first_name": "New",
            "last_name": "Hire",
            "email": email,
            "phone": "+919800998877",
            "gender": "Male",
            "marital_status": "Single",
            "date_of_birth": "1996-06-06",
            "joining_date": "2026-06-01",
            "department": self.dept.id,
            "designation": self.desig.id,
            "employment_type": "Full-Time",
            "basic_salary": 55000,
        }

    def test_manager_grant_and_revoke_permissions_dynamically(self):
        mgr_role_id = self.roles["MANAGER"]["id"]
        orig_mgr_perms = list(self.roles["MANAGER"]["permissions"])

        # 1. Manager starts WITHOUT employee.create -> blocked (403) & absent from /me/
        self.client.force_authenticate(user=self.mgr_user)
        me_before = self.client.get("/api/auth/me/").json()
        self.assertNotIn("employee.create", me_before["permissions"])
        self.assertEqual(
            self.client.post("/api/employees/employees/", self._emp_payload("m1@dynrbac.io"), format="json").status_code,
            403,
        )

        # 2. Admin grants employee.create to MANAGER -> Manager sees it in /me/ & can onboard!
        self.client.force_authenticate(user=self.admin_user)
        up_r = self.client.patch(
            f"/api/auth/roles/{mgr_role_id}/",
            {"permission_codes": [*orig_mgr_perms, "employee.create"]},
            format="json",
        )
        self.assertEqual(up_r.status_code, 200)

        self.client.force_authenticate(user=self.mgr_user)
        me_after = self.client.get("/api/auth/me/").json()
        self.assertIn("employee.create", me_after["permissions"])
        create_r = self.client.post("/api/employees/employees/", self._emp_payload("m1@dynrbac.io"), format="json")
        self.assertEqual(create_r.status_code, 201, create_r.content)

        # 3. Admin revokes employee.create AND leave.view/leave.approve from MANAGER
        # -> Manager immediately loses create ability AND company-wide leave visibility!
        self.client.force_authenticate(user=self.admin_user)
        self.client.patch(
            f"/api/auth/roles/{mgr_role_id}/",
            {"permission_codes": ["attendance.mark", "leave.create"]},
            format="json",
        )
        self.client.force_authenticate(user=self.mgr_user)
        self.assertEqual(
            self.client.post("/api/employees/employees/", self._emp_payload("m2@dynrbac.io"), format="json").status_code,
            403,
        )
        leaves_r = self.client.get("/api/leave/requests/").json()
        leave_rows = leaves_r if isinstance(leaves_r, list) else leaves_r.get("results", [])
        self.assertEqual(len(leave_rows), 0)  # Sam's leave is hidden once leave.view/approve revoked
        self.assertEqual(
            self.client.post(f"/api/leave/requests/{self.staff_leave.id}/approve/", {}, format="json").status_code,
            403,
        )

    def test_custom_upcoming_role_grant_and_revoke_all_modules(self):
        # Create an upcoming custom role with ZERO permissions initially
        self.client.force_authenticate(user=self.admin_user)
        custom_r = self.client.post(
            "/api/auth/roles/",
            {"role_name": "Ops Partner", "role_code": "OPS_PARTNER", "permission_codes": []},
            format="json",
        )
        self.assertEqual(custom_r.status_code, 201)
        custom_role_id = custom_r.json()["id"]

        custom_emp = Employee.objects.create(
            company=self.company,
            first_name="Omar",
            last_name="Ops",
            email="omar@dynrbac.io",
            phone="+919800112255",
            gender="Male",
            marital_status="Single",
            date_of_birth="1993-03-03",
            department=self.dept,
            designation=self.desig,
            joining_date="2026-01-01",
        )
        self.client.post(
            "/api/auth/users/",
            {
                "email": "omar@dynrbac.io",
                "username": "omar_ops",
                "password": "Password123!",
                "role": custom_role_id,
                "employee_id": custom_emp.id,
            },
            format="json",
        )
        omar_user = User.objects.get(email="omar@dynrbac.io")

        cat = AssetCategory.objects.filter(company=self.company).first()
        lt = LeaveType.objects.filter(company=self.company, is_active=True).first()

        # 1. With 0 permissions -> all guarded endpoints return 403
        self.client.force_authenticate(user=omar_user)
        self.assertEqual(self.client.get("/api/auth/me/").json()["permissions"], [])
        self.assertEqual(self.client.post("/api/employees/employees/", self._emp_payload("o1@dynrbac.io"), format="json").status_code, 403)
        self.assertEqual(self.client.post("/api/attendance/check-in/", {}, format="json").status_code, 403)
        self.assertEqual(
            self.client.post("/api/leave/requests/apply/", {"leave_type": lt.id, "start_date": "2026-12-12", "end_date": "2026-12-12", "reason": "No perm"}, format="json").status_code,
            403,
        )
        self.assertEqual(self.client.post(f"/api/leave/requests/{self.staff_leave.id}/approve/", {}, format="json").status_code, 403)
        self.assertEqual(self.client.post("/api/payroll/cycles/", {"month": 12, "year": 2026, "start_date": "2026-12-01", "end_date": "2026-12-31", "total_working_days": 30}, format="json").status_code, 403)
        self.assertEqual(self.client.post("/api/inventory/assets/create/", {"category": cat.id, "asset_tag": "OPS-01", "name": "Ops Mac"}, format="json").status_code, 403)
        self.assertEqual(self.client.get("/api/reports/employees/summary/").status_code, 403)
        self.assertEqual(self.client.post("/api/ai/chat/", {"question": "What is my leave balance?"}, format="json").status_code, 403)

        # 2. Admin grants specific permissions -> those exact modules work immediately
        self.client.force_authenticate(user=self.admin_user)
        self.client.patch(
            f"/api/auth/roles/{custom_role_id}/",
            {
                "permission_codes": [
                    "employee.create",
                    "employee.view",
                    "attendance.mark",
                    "leave.create",
                    "leave.approve",
                    "payroll.generate",
                    "inventory.create",
                    "inventory.view",
                    "reports.view",
                    "ai.chat",
                ]
            },
            format="json",
        )
        self.client.force_authenticate(user=omar_user)
        self.assertEqual(self.client.post("/api/employees/employees/", self._emp_payload("o1@dynrbac.io"), format="json").status_code, 201)
        self.assertEqual(self.client.post("/api/attendance/check-in/", {}, format="json").status_code, 200)
        self.assertEqual(
            self.client.post("/api/leave/requests/apply/", {"leave_type": lt.id, "start_date": "2026-12-12", "end_date": "2026-12-12", "reason": "Granted"}, format="json").status_code,
            201,
        )
        self.assertEqual(self.client.post(f"/api/leave/requests/{self.staff_leave.id}/approve/", {"approval_reason": "OK"}, format="json").status_code, 200)
        self.assertEqual(self.client.post("/api/payroll/cycles/", {"month": 12, "year": 2026, "start_date": "2026-12-01", "end_date": "2026-12-31", "total_working_days": 30}, format="json").status_code, 201)
        self.assertEqual(self.client.post("/api/inventory/assets/create/", {"category": cat.id, "asset_tag": "OPS-01", "name": "Ops Mac"}, format="json").status_code, 201)
        self.assertEqual(self.client.get("/api/reports/employees/summary/").status_code, 200)
        self.assertEqual(self.client.post("/api/ai/chat/", {"question": "What is my leave balance?"}, format="json").status_code, 200)

    def test_upcoming_company_role_permissions_and_roles_stay_strictly_isolated(self):
        # 1. Register an upcoming Company B -> auto-bootstraps isolated roles, LOP, and SalaryStructure
        reg_b = self.client.post(
            "/api/auth/register/",
            {
                "company_name": "NewHorizon Corp",
                "email": "founder@newhorizon.io",
                "username": "nh_founder",
                "password": "Password123!",
                "confirm_password": "Password123!",
            },
            format="json",
        )
        self.assertEqual(reg_b.status_code, 201)
        company_b = Company.objects.get(company_name="NewHorizon Corp")
        admin_b = User.objects.get(email="founder@newhorizon.io")
        self.assertTrue(LeaveType.objects.filter(company=company_b, leave_code="LOP", is_paid=False).exists())

        self.client.force_authenticate(user=admin_b)
        roles_b = {r["role_code"]: r for r in self.client.get("/api/auth/roles/").json()}
        self.assertTrue({"ADMIN", "HR", "MANAGER", "EMPLOYEE"}.issubset(roles_b.keys()))
        dept_b = Department.objects.filter(company=company_b).first()
        desig_b = Designation.objects.filter(company=company_b).first()
        mgr_emp_b = Employee.objects.create(
            company=company_b,
            first_name="Ben",
            last_name="Manager",
            email="ben@newhorizon.io",
            phone="+919811223344",
            gender="Male",
            marital_status="Single",
            date_of_birth="1991-01-01",
            department=dept_b,
            designation=desig_b,
            joining_date="2026-01-01",
        )
        self.client.post(
            "/api/auth/users/",
            {
                "email": "ben@newhorizon.io",
                "username": "ben_mgr",
                "password": "Password123!",
                "role": roles_b["MANAGER"]["id"],
                "employee_id": mgr_emp_b.id,
            },
            format="json",
        )
        mgr_b = User.objects.get(email="ben@newhorizon.io")

        # 2. Company A grants employee.create to Company A's MANAGER -> Company B's MANAGER MUST stay blocked (403)
        self.client.force_authenticate(user=self.admin_user)
        mgr_a_role_id = self.roles["MANAGER"]["id"]
        orig_a_perms = list(self.roles["MANAGER"]["permissions"])
        self.client.patch(
            f"/api/auth/roles/{mgr_a_role_id}/",
            {"permission_codes": [*orig_a_perms, "employee.create"]},
            format="json",
        )

        self.client.force_authenticate(user=mgr_b)
        me_b = self.client.get("/api/auth/me/").json()
        self.assertNotIn("employee.create", me_b["permissions"])
        self.assertEqual(
            self.client.post("/api/employees/employees/", self._emp_payload("b1@newhorizon.io"), format="json").status_code,
            403,
        )

        # 3. Cross-company role tampering & cross-company role/user assignment blocked
        self.client.force_authenticate(user=self.admin_user)
        self.assertEqual(
            self.client.patch(
                f"/api/auth/roles/{roles_b['MANAGER']['id']}/",
                {"permission_codes": ["employee.create"]},
                format="json",
            ).status_code,
            404,
        )
        cross_user_r = self.client.post(
            "/api/auth/users/",
            {
                "email": "hack@dynrbac.io",
                "username": "hack_dyn",
                "password": "Password123!",
                "role": roles_b["ADMIN"]["id"],
            },
            format="json",
        )
        self.assertEqual(cross_user_r.status_code, 400)

        # 4. Model-level defense-in-depth: even if role.company != user.company, permissions evaluate to False / []
        mismatched = User(
            email="mismatch@dynrbac.io",
            username="mismatch_user",
            company=self.company,
            role=admin_b.role,
            is_active=True,
        )
        self.assertFalse(mismatched.has_perm_code("employee.create"))
        with self.assertRaises(Exception):
            mismatched.full_clean()

    def test_wired_cancel_deactivate_export_permissions_and_retired_codes(self):
        # 1. Retired placeholder permissions do not appear in /api/auth/permissions/
        self.client.force_authenticate(user=self.admin_user)
        catalog_codes = {p["permission_code"] for p in self.client.get("/api/auth/permissions/").json()}
        for dead in ("ai.ocr", "ai.predictions", "company.view", "settings.audit", "inventory.delete", "leave.update"):
            self.assertNotIn(dead, catalog_codes)
        self.assertTrue({"leave.cancel", "employee.delete", "reports.export", "employee.export"}.issubset(catalog_codes))

        # 2. Custom role WITHOUT leave.cancel, employee.delete, or reports.export -> all blocked (403)
        custom_r = self.client.post(
            "/api/auth/roles/",
            {
                "role_name": "Limited Specialist",
                "role_code": "LIMITED_SPEC",
                "permission_codes": ["leave.create", "employee.view", "reports.view"],
            },
            format="json",
        )
        self.assertEqual(custom_r.status_code, 201)
        spec_role_id = custom_r.json()["id"]
        spec_emp = Employee.objects.create(
            company=self.company,
            first_name="Lia",
            last_name="Spec",
            email="lia@dynrbac.io",
            phone="+919800112299",
            gender="Female",
            marital_status="Single",
            date_of_birth="1995-04-04",
            department=self.dept,
            designation=self.desig,
            joining_date="2026-01-01",
        )
        self.client.post(
            "/api/auth/users/",
            {
                "email": "lia@dynrbac.io",
                "username": "lia_spec",
                "password": "Password123!",
                "role": spec_role_id,
                "employee_id": spec_emp.id,
            },
            format="json",
        )
        lia_user = User.objects.get(email="lia@dynrbac.io")

        self.client.force_authenticate(user=lia_user)
        lv_r = self.client.post(
            "/api/leave/requests/apply/",
            {
                "leave_type": LeaveType.objects.filter(company=self.company, is_active=True).first().id,
                "start_date": "2026-12-21",
                "end_date": "2026-12-21",
                "reason": "Cancel test",
            },
            format="json",
        )
        self.assertEqual(lv_r.status_code, 201)
        lia_lv_id = lv_r.json()["leave_request"]["id"]

        # Blocked without leave.cancel / employee.delete / reports.export / employee.export
        self.assertEqual(self.client.post(f"/api/leave/requests/{lia_lv_id}/cancel/", {}, format="json").status_code, 403)
        self.assertEqual(self.client.delete(f"/api/employees/employees/{self.staff_emp.id}/").status_code, 403)
        self.assertEqual(self.client.get("/api/data-exchange/export/?module=employees&format=csv").status_code, 403)
        self.assertEqual(self.client.get("/api/data-exchange/export/?module=leave&format=csv").status_code, 403)

        # 3. Grant leave.cancel, employee.delete, reports.export + leave.view (WITHOUT payroll.view!)
        self.client.force_authenticate(user=self.admin_user)
        self.client.patch(
            f"/api/auth/roles/{spec_role_id}/",
            {
                "permission_codes": [
                    "leave.create",
                    "leave.cancel",
                    "leave.view",
                    "employee.view",
                    "employee.delete",
                    "reports.view",
                    "reports.export",
                ]
            },
            format="json",
        )

        self.client.force_authenticate(user=lia_user)
        # Can cancel own leave; cannot self-deactivate; can deactivate Sam; can export employees & leave; STILL 403 on payroll export without payroll.view!
        self.assertEqual(self.client.post(f"/api/leave/requests/{lia_lv_id}/cancel/", {"remarks": "Changed plans"}, format="json").status_code, 200)
        self.assertEqual(self.client.delete(f"/api/employees/employees/{spec_emp.id}/").status_code, 400)
        self.assertEqual(self.client.delete(f"/api/employees/employees/{self.staff_emp.id}/").status_code, 204)

        emp_csv = self.client.get("/api/data-exchange/export/?module=employees&format=csv")
        self.assertEqual(emp_csv.status_code, 200)
        self.assertIn("lia@dynrbac.io", emp_csv.content.decode())
        lv_xlsx = self.client.get("/api/data-exchange/export/?module=leave&format=excel")
        self.assertEqual(lv_xlsx.status_code, 200)
        self.assertIn("spreadsheetml", lv_xlsx["Content-Type"])
        self.assertEqual(self.client.get("/api/data-exchange/export/?module=payroll&format=csv").status_code, 403)

        # 4. Cross-company export isolation: Company B export never leaks Company A staff
        reg_c = self.client.post(
            "/api/auth/register/",
            {
                "company_name": "IsoExport Corp",
                "email": "boss@isoexport.io",
                "username": "iso_boss",
                "password": "Password123!",
                "confirm_password": "Password123!",
            },
            format="json",
        )
        self.assertEqual(reg_c.status_code, 201)
        boss_c = User.objects.get(email="boss@isoexport.io")
        self.client.force_authenticate(user=boss_c)
        c_csv = self.client.get("/api/data-exchange/export/?module=employees&format=csv")
        self.assertEqual(c_csv.status_code, 200)
        self.assertNotIn("lia@dynrbac.io", c_csv.content.decode())

    def test_hierarchy_prevents_manager_or_hr_from_editing_founder_or_self_salary(self):
        # Grant employee.update + employee.delete + payroll.generate to MANAGER
        self.client.force_authenticate(user=self.admin_user)
        mgr_role_id = self.roles["MANAGER"]["id"]
        orig_mgr_perms = list(self.roles["MANAGER"]["permissions"])
        self.client.patch(
            f"/api/auth/roles/{mgr_role_id}/",
            {"permission_codes": [*orig_mgr_perms, "employee.update", "employee.delete", "payroll.generate"]},
            format="json",
        )

        # Create HR user (rank 3) and Founder employee record
        hr_emp = Employee.objects.create(
            company=self.company,
            first_name="Hannah",
            last_name="HR",
            email="hannah@dynrbac.io",
            phone="+919800112266",
            gender="Female",
            marital_status="Single",
            date_of_birth="1990-02-02",
            department=self.dept,
            designation=self.desig,
            joining_date="2026-01-01",
            basic_salary=Decimal("80000.00"),
        )
        self.client.post(
            "/api/auth/users/",
            {
                "email": "hannah@dynrbac.io",
                "username": "hannah_hr",
                "password": "Password123!",
                "role": self.roles["HR"]["id"],
                "employee_id": hr_emp.id,
            },
            format="json",
        )
        hr_user = User.objects.get(email="hannah@dynrbac.io")
        founder_emp = Employee.objects.get(user_account=self.admin_user)

        # Create & process a payroll cycle so we can also test payslip adjustments
        from payroll.services import PayrollService
        svc = PayrollService(company=self.company, user=self.admin_user)
        svc.revise_employee_salary(employee=hr_emp, basic_salary=Decimal("80000.00"), remarks="Initial")
        svc.revise_employee_salary(employee=self.mgr_emp, basic_salary=Decimal("70000.00"), remarks="Initial")
        svc.revise_employee_salary(employee=self.staff_emp, basic_salary=Decimal("50000.00"), remarks="Initial")
        cyc = svc.create_payroll_cycle(
            month=10,
            year=2026,
            start_date=date(2026, 10, 1),
            end_date=date(2026, 10, 31),
            total_working_days=30,
        )
        svc.activate_payroll_cycle(cycle=cyc)
        run = svc.create_payroll_run(cycle=cyc)
        svc.process_payroll_run(payroll_run=run)
        founder_slip = Payslip.objects.get(payroll_run=run, employee=founder_emp)
        mgr_slip = Payslip.objects.get(payroll_run=run, employee=self.mgr_emp)
        staff_slip = Payslip.objects.get(payroll_run=run, employee=self.staff_emp)

        # Wait: ensure Manager has rank 2 if not holding payroll.generate -> test BOTH pure Manager (rank 2)
        # and Manager with employee.update only! First revert payroll.generate so Manager stays rank 2:
        self.client.patch(
            f"/api/auth/roles/{mgr_role_id}/",
            {"permission_codes": [*orig_mgr_perms, "employee.update", "employee.delete"]},
            format="json",
        )

        # As Manager (rank 2): CANNOT edit Founder salary (403), CANNOT edit HR salary (403),
        # CANNOT edit own salary (403), CANNOT deactivate Founder (403),
        # CAN edit subordinate Staff salary (200)!
        self.client.force_authenticate(user=self.mgr_user)
        self.assertEqual(
            self.client.post(f"/api/payroll/employees/{founder_emp.id}/salary/", {"basic_salary": "10000.00", "remarks": "Tamper"}, format="json").status_code,
            403,
        )
        self.assertEqual(
            self.client.patch(f"/api/employees/employees/{founder_emp.id}/", {"basic_salary": "10000.00"}, format="json").status_code,
            403,
        )
        self.assertEqual(
            self.client.delete(f"/api/employees/employees/{founder_emp.id}/").status_code,
            403,
        )
        self.assertEqual(
            self.client.post(f"/api/payroll/employees/{hr_emp.id}/salary/", {"basic_salary": "10000.00", "remarks": "Tamper HR"}, format="json").status_code,
            403,
        )
        self.assertEqual(
            self.client.post(f"/api/payroll/employees/{self.mgr_emp.id}/salary/", {"basic_salary": "999999.00", "remarks": "Self raise"}, format="json").status_code,
            403,
        )
        self.assertEqual(
            self.client.post(f"/api/payroll/employees/{self.staff_emp.id}/salary/", {"basic_salary": "58000.00", "remarks": "Subordinate increment"}, format="json").status_code,
            200,
        )

        # As HR (rank 3): CANNOT edit Founder salary or Founder payslip or self-payslip (403),
        # CAN adjust Manager's and Staff's payslips (201) & revise Manager's salary (200)!
        self.client.force_authenticate(user=hr_user)
        self.assertEqual(
            self.client.post(f"/api/payroll/employees/{founder_emp.id}/salary/", {"basic_salary": "5000.00", "remarks": "HR tamper"}, format="json").status_code,
            403,
        )
        self.assertEqual(
            self.client.post(f"/api/payroll/payslips/{founder_slip.id}/adjust/", {"adjustment_type": "Deduction", "title": "Tamper", "amount": "500.00", "reason": "No"}, format="json").status_code,
            403,
        )
        self.assertEqual(
            self.client.post(f"/api/payroll/employees/{self.mgr_emp.id}/salary/", {"basic_salary": "72000.00", "remarks": "HR approved increment"}, format="json").status_code,
            200,
        )
        self.assertEqual(
            self.client.post(f"/api/payroll/payslips/{mgr_slip.id}/adjust/", {"adjustment_type": "Earning", "title": "Bonus", "amount": "1500.00", "reason": "Good Q3"}, format="json").status_code,
            201,
        )
        self.assertEqual(
            self.client.post(f"/api/payroll/payslips/{staff_slip.id}/adjust/", {"adjustment_type": "Earning", "title": "Bonus", "amount": "1000.00", "reason": "Spot bonus"}, format="json").status_code,
            201,
        )

        # As Founder / Admin (rank 4): CAN edit Founder's own salary & adjust Founder payslip (200/201)!
        self.client.force_authenticate(user=self.admin_user)
        self.assertEqual(
            self.client.post(f"/api/payroll/employees/{founder_emp.id}/salary/", {"basic_salary": "120000.00", "remarks": "Founder revision"}, format="json").status_code,
            200,
        )
        self.assertEqual(
            self.client.post(f"/api/payroll/payslips/{founder_slip.id}/adjust/", {"adjustment_type": "Earning", "title": "Dividend Bonus", "amount": "5000.00", "reason": "Owner draw"}, format="json").status_code,
            201,
        )
