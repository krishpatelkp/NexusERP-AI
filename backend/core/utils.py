def normalize_email(
    email,
):
    return email.strip().lower()


def normalize_uppercase(
    value,
):
    return value.strip().upper()


def normalize_string(
    value,
):
    return value.strip()


def get_user_company(user):
    """
    Safely retrieves the company instance associated with a user or request.
    Handles:
    - User with direct `company` foreign key (admin, HR, regular user)
    - User with reverse `employee_profile.company` relation
    - Fallback for superusers if needed (e.g. first company in DB)
    - None if unauthenticated or no company found
    """
    if not user or not getattr(user, "is_authenticated", False):
        return None
    company = getattr(user, "company", None)
    if company:
        return company
    emp_profile = getattr(user, "employee_profile", None)
    if emp_profile and getattr(emp_profile, "company", None):
        return emp_profile.company
    if getattr(user, "is_superuser", False):
        from company.models import Company
        return Company.objects.first()
    return None


def get_user_authority_rank(user):
    """
    Numeric authority rank within a company workspace:
      4 = Top Admin / Founder / Owner / Superuser / Staff
      3 = HR / Payroll Authority
      2 = Department Manager / Supervisor
      1 = Standard Employee / Specialist
    Respects cross-company role isolation (foreign role yields rank 1).
    """
    if not user or not getattr(user, "is_authenticated", False):
        return 0
    if getattr(user, "is_superuser", False) or getattr(user, "is_staff", False):
        return 4

    role = getattr(user, "role", None)
    if role is not None and getattr(user, "company_id", None) and getattr(role, "company_id", None) != user.company_id:
        return 1

    role_code = (getattr(role, "role_code", "") or "").upper()
    role_name = (getattr(role, "role_name", "") or "").upper()
    if role_code in {"ADMIN", "OWNER"} or "ADMIN" in role_name or "OWNER" in role_name:
        return 4
    if role_code == "HR" or user.has_perm_code("payroll.generate") or user.has_perm_code("payroll.approve"):
        return 3
    if role_code == "MANAGER" or user.has_perm_code("leave.approve") or user.has_perm_code("employee.view"):
        return 2
    return 1


def get_employee_authority_rank(employee):
    """Return the authority rank of an Employee based on their linked user account."""
    if not employee:
        return 1
    user_acc = getattr(employee, "user_account", None)
    if user_acc:
        return get_user_authority_rank(user_acc)
    return 1


def can_manage_employee_record(actor_user, target_employee):
    """
    Enforce enterprise hierarchy for salary revisions, payslip adjustments,
    and employee deactivation:
      - Rank 4 (Founder/Admin/Owner) can manage any employee in their company.
      - Non-Admin roles (Manager, HR, custom roles) CANNOT modify:
          * their own linked employee profile,
          * their reporting manager, or
          * any peer or higher-ranking employee (target_rank >= actor_rank).
    Returns (allowed: bool, reason: str).
    """
    actor_rank = get_user_authority_rank(actor_user)
    if actor_rank >= 4:
        return True, ""

    if target_employee.user_account_id and target_employee.user_account_id == getattr(actor_user, "id", None):
        return False, "You cannot modify your own salary, status, or payslip adjustments."

    actor_emp = getattr(actor_user, "employee_profile", None)
    if actor_emp and getattr(actor_emp, "reporting_manager_id", None) == target_employee.id:
        return False, "You cannot modify your reporting manager's salary or status."

    target_rank = get_employee_authority_rank(target_employee)
    if target_rank >= actor_rank:
        return False, "You cannot modify the salary or status of a peer or higher-ranking user (Founder / Admin / HR)."

    return True, ""