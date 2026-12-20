"""
Workspace Bootstrapper for NexusERP-AI
Creates isolated default configuration, roles, permissions, departments,
designations, shift, leave types, asset categories, and founder employee profile
for newly registered company workspaces.
"""
import uuid
from datetime import date
from django.utils import timezone
from django.db import transaction
from django.db.models import Q

from accounts.models import Role, Permission, RolePermission
from accounts.management.commands.seed_permissions import PERMISSIONS as CATALOG_PERMISSIONS
from company.models import Company
from employees.models import Department, Designation, Shift, Employee, EmployeeShiftAssignment
from leave_management.models import LeaveType, LeaveBalance
from inventory.models import AssetCategory
from payroll.models import (
    CalculationType,
    ComponentType,
    EmployeeSalary,
    SalaryComponent,
    SalaryStructure,
    SalaryStructureComponent,
)


def ensure_permissions_seeded():
    """Ensure the standard permission catalog exists in the database and retire removed codes."""
    deprecated_codes = [
        "ai.analytics", "ai.predictions", "ai.ocr", "ai.reports",
        "company.view", "company.update", "company.settings",
        "attendance.export",
        "leave.update",
        "payroll.update", "payroll.export",
        "inventory.delete", "inventory.export",
        "reports.schedule",
        "notifications.view", "notifications.send", "notifications.manage",
        "settings.view", "settings.update", "settings.audit",
    ]
    Permission.objects.filter(permission_code__in=deprecated_codes, is_active=True).update(is_active=False)
    RolePermission.objects.filter(permission__permission_code__in=deprecated_codes, is_active=True).update(is_active=False)

    existing = set(Permission.objects.values_list("permission_code", flat=True))
    to_create = [
        Permission(
            permission_name=item["permission_name"],
            permission_code=item["permission_code"].strip().lower(),
            description=item.get("description", ""),
            is_active=True,
        )
        for item in CATALOG_PERMISSIONS
        if item["permission_code"].strip().lower() not in existing
    ]
    if to_create:
        Permission.objects.bulk_create(to_create, ignore_conflicts=True)


def ensure_default_salary_structure(company: Company):
    """Ensure a company has a default SalaryStructure with standard earnings & deductions."""
    from datetime import date as dt_date

    structure = SalaryStructure.objects.filter(company=company, is_active=True).first()
    if structure:
        return structure

    structure, _ = SalaryStructure.objects.get_or_create(
        company=company,
        name="Standard Compensation Structure",
        defaults={
            "description": "Default salary structure with Basic, HRA, and Provident Fund.",
            "effective_from": dt_date(2026, 1, 1),
            "is_active": True,
        },
    )

    defaults = [
        ("Basic Salary", "BASIC", ComponentType.EARNING, CalculationType.PERCENTAGE, 100, 1),
        ("House Rent Allowance", "HRA", ComponentType.EARNING, CalculationType.PERCENTAGE, 40, 2),
        ("Provident Fund", "PF", ComponentType.DEDUCTION, CalculationType.PERCENTAGE, 12, 3),
    ]
    for name, code, ctype, calc, val, order in defaults:
        comp, _ = SalaryComponent.objects.get_or_create(
            company=company,
            code=code,
            defaults={
                "name": name,
                "component_type": ctype,
                "calculation_type": calc,
                "default_value": val,
                "is_active": True,
            },
        )
        SalaryStructureComponent.objects.get_or_create(
            structure=structure,
            component=comp,
            defaults={
                "display_order": order,
                "is_active": True,
            },
        )

    return structure


def _assign_role_permissions(role: Role, perm_codes):
    perms = Permission.objects.filter(permission_code__in=perm_codes, is_active=True)
    for perm in perms:
        RolePermission.objects.get_or_create(
            role=role,
            permission=perm,
            defaults={"is_active": True},
        )


def _get_or_create_role(company: Company, role_code: str, role_name: str, description: str):
    existing = (
        Role.objects.filter(company=company)
        .filter(Q(role_code__iexact=role_code) | Q(role_name__iexact=role_name))
        .first()
    )
    if existing:
        return existing, False
    role = Role.objects.create(
        company=company,
        role_code=role_code,
        role_name=role_name,
        description=description,
        is_active=True,
    )
    return role, True


@transaction.atomic
def bootstrap_workspace(company: Company, user=None):
    """
    Sets up a complete, isolated workspace environment for a new company.
    """
    if not company:
        return None

    ensure_permissions_seeded()

    # 1. Standard Enterprise Roles & Permissions
    admin_role = Role.objects.filter(company=company, role_code="ADMIN").first()
    if not admin_role:
        admin_role = Role.objects.create(
            company=company,
            role_name="Admin",
            role_code="ADMIN",
            description="Company Owner & System Administrator",
            is_active=True,
        )

    all_perm_codes = list(Permission.objects.filter(is_active=True).values_list("permission_code", flat=True))
    _assign_role_permissions(admin_role, all_perm_codes)

    hr_role, hr_created = _get_or_create_role(
        company=company,
        role_code="HR",
        role_name="HR Manager",
        description="Human Resources, Payroll & Workforce Operations",
    )
    hr_perms = [
        c for c in all_perm_codes
        if not c.startswith("settings.")
    ]
    if hr_created or not hr_role.role_permissions.exists():
        _assign_role_permissions(hr_role, hr_perms)

    manager_role, mgr_created = _get_or_create_role(
        company=company,
        role_code="MANAGER",
        role_name="Department Manager",
        description="Team attendance, leave approvals, and operational reporting",
    )
    if mgr_created or not manager_role.role_permissions.exists():
        _assign_role_permissions(
            manager_role,
            [
                "employee.view",
                "department.view",
                "designation.view",
                "shift.view",
                "attendance.view",
                "attendance.mark",
                "attendance.approve",
                "leave.view",
                "leave.create",
                "leave.approve",
                "leave.reject",
                "leave.cancel",
                "inventory.view",
                "reports.view",
                "ai.chat",
            ],
        )

    employee_role, emp_created = _get_or_create_role(
        company=company,
        role_code="EMPLOYEE",
        role_name="Employee",
        description="Self-service attendance, leave requests, payslips, and assigned assets",
    )
    if emp_created or not employee_role.role_permissions.exists():
        _assign_role_permissions(
            employee_role,
            [
                "attendance.mark",
                "leave.create",
                "leave.cancel",
                "ai.chat",
            ],
        )

    # 2. Default Departments
    default_departments = [
        ("Engineering", "ENG", "Technical Architecture, Software Development & Infrastructure"),
        ("Human Resources", "HR", "People Operations, Talent Acquisition & Workforce Care"),
        ("Finance & Accounts", "FIN", "Corporate Accounting, Payroll & Financial Compliance"),
        ("Operations", "OPS", "Business Operations, Facilities & Equipment Logistics"),
        ("Sales & Marketing", "SAL", "Client Success, Growth & Corporate Revenue"),
    ]
    created_depts = {}
    for name, code, desc in default_departments:
        dept, _ = Department.objects.get_or_create(
            company=company,
            department_code=code,
            defaults={
                "department_name": name,
                "description": desc,
                "is_active": True,
            },
        )
        created_depts[code] = dept

    # 3. Default Designations
    default_designations = [
        ("Director & Founder", "DIR", "Executive Leadership & Corporate Direction"),
        ("Senior Software Engineer", "SWE", "Full-Stack Development & Architecture"),
        ("HR Operations Lead", "HRS", "People Operations & HR Administration"),
        ("Financial Analyst", "FA", "Corporate Accounts & Payroll Auditing"),
    ]
    created_desigs = {}
    for name, code, desc in default_designations:
        desig, _ = Designation.objects.get_or_create(
            company=company,
            designation_code=code,
            defaults={
                "designation_name": name,
                "description": desc,
                "is_active": True,
            },
        )
        created_desigs[code] = desig

    # 4. Default Shift (General Shift 09:00 - 18:00)
    default_shift = Shift.objects.filter(company=company, is_default=True).first()
    if not default_shift:
        default_shift = Shift.objects.filter(company=company, shift_code="GEN").first()
    if not default_shift:
        default_shift = Shift.objects.create(
            company=company,
            shift_name="General Day Shift",
            shift_code="GEN",
            start_time="09:00:00",
            end_time="18:00:00",
            grace_minutes=15,
            is_default=True,
            is_active=True,
        )

    # 5. Default Leave Types
    default_leave_types = [
        ("Casual Leave", "CL", "Standard paid casual leave days", 12, True),
        ("Sick Leave", "SL", "Medical and health-related leave", 10, True),
        ("Paid Time Off", "PTO", "Annual paid vacation and personal leave", 15, True),
        ("Unpaid Leave (LOP)", "LOP", "Loss of Pay unpaid leave deducted in payroll", 365, False),
    ]
    created_leave_types = []
    for name, code, desc, max_days, is_paid in default_leave_types:
        lt, _ = LeaveType.objects.get_or_create(
            company=company,
            leave_code=code,
            defaults={
                "leave_name": name,
                "description": desc,
                "max_days_per_year": max_days,
                "max_consecutive_days": min(max_days, 30 if not is_paid else 5),
                "is_paid": is_paid,
                "is_active": True,
            },
        )
        created_leave_types.append(lt)

    # 6. Default Asset Categories
    default_asset_categories = [
        ("Laptops & Workstations", "Portable computers, developer laptops and towers"),
        ("Monitors & Displays", "External 4K displays and workstation monitors"),
        ("Mobile Devices", "Company smartphones and testing tablets"),
        ("Office Infrastructure", "Desks, ergonomic chairs and facility equipment"),
    ]
    for cat_name, cat_desc in default_asset_categories:
        AssetCategory.objects.get_or_create(
            company=company,
            name=cat_name,
            defaults={
                "description": cat_desc,
                "is_active": True,
            },
        )

    ensure_default_salary_structure(company)

    # 7. Founder Employee Profile
    if user:
        # Assign role and company
        user.company = company
        user.role = admin_role
        user.is_staff = True
        user.save(update_fields=["company", "role", "is_staff"])

        # Check if an Employee profile already exists
        emp = getattr(user, "employee_profile", None)
        if not emp:
            emp = Employee.objects.filter(company=company, email=user.email).first()

        if not emp:
            emp_code = f"EMP-{uuid.uuid4().hex[:4].upper()}"
            eng_dept = created_depts.get("ENG")
            founder_desig = created_desigs.get("DIR")

            emp = Employee.objects.create(
                employee_id=emp_code,
                first_name=user.username or "Admin",
                last_name="Executive",
                gender="Male",
                marital_status="Single",
                blood_group="O+",
                date_of_birth=date(1995, 1, 1),
                email=user.email,
                phone=user.phone_number or "+919876543210",
                company=company,
                department=eng_dept,
                designation=founder_desig,
                user_account=user,
                employment_type="Full-Time",
                joining_date=timezone.localdate(),
                basic_salary=100000.00,
                employee_status="Active",
                is_active=True,
            )

        # 8. Initialize Leave Balances, Shift, and Salary for Founder Employee
        current_year = timezone.localdate().year
        for lt in created_leave_types:
            LeaveBalance.objects.get_or_create(
                company=company,
                employee=emp,
                leave_type=lt,
                year=current_year,
                defaults={
                    "allocated_days": lt.max_days_per_year,
                    "remaining_days": lt.max_days_per_year,
                    "used_days": 0,
                },
            )

        EmployeeShiftAssignment.objects.get_or_create(
            employee=emp,
            is_active=True,
            defaults={
                "shift": default_shift,
                "effective_from": emp.joining_date or timezone.localdate(),
            },
        )

        salary_structure = ensure_default_salary_structure(company)
        if not EmployeeSalary.objects.filter(employee=emp, company=company, is_active=True).exists():
            EmployeeSalary.objects.create(
                company=company,
                employee=emp,
                structure=salary_structure,
                basic_salary=emp.basic_salary or 100000.00,
                effective_from=emp.joining_date or timezone.localdate(),
                is_active=True,
            )

    return company
