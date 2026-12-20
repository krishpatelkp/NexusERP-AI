"""
==========================================================
NexusERP-AI — Self-Service Employee Tools
==========================================================

Personal tools scoped strictly to the logged-in user's own
employee_profile (leave balance, own payslips, own assets, own attendance).
"""

from django.utils import timezone

from ai.tools.base import BaseTool, ToolContext, ToolResult
from attendance.models import Attendance, AttendanceStatus
from inventory.models import AssetAssignment
from leave_management.models import LeaveBalance
from payroll.models import Payslip


class MyLeaveBalanceTool(BaseTool):
    name = "my_leave_balance"
    description = (
        "Returns ONLY the currently logged-in user's personal leave balances. "
        "Use for questions like 'What is my leave balance?' or 'How many leaves do I have left?'."
    )
    required_permissions = ()

    def execute(self, context: ToolContext, **kwargs) -> ToolResult:
        emp = getattr(context.user, "employee_profile", None)
        if not emp or emp.company_id != getattr(context.company, "id", None):
            return ToolResult(success=True, tool=self.name, data=[], message="No employee profile is linked to your company account.")
        year = timezone.localdate().year
        balances = list(
            LeaveBalance.objects.filter(employee=emp, company=context.company, year=year)
            .select_related("leave_type")
            .values("leave_type__leave_name", "allocated_days", "used_days", "remaining_days")
        )
        if not balances:
            return ToolResult(success=True, tool=self.name, data=[], message="No leave balances found for the current year.")
        parts = [f"{b['leave_type__leave_name']}: {b['remaining_days']} of {b['allocated_days']} days remaining" for b in balances]
        return ToolResult(success=True, tool=self.name, data=balances, message="Your leave balances: " + "; ".join(parts) + ".")


class MyPayslipsTool(BaseTool):
    name = "my_payslips"
    description = (
        "Returns ONLY the currently logged-in user's personal payslips. "
        "Use for questions like 'Show my last payslip' or 'What is my net salary?'."
    )
    required_permissions = ()

    def execute(self, context: ToolContext, **kwargs) -> ToolResult:
        emp = getattr(context.user, "employee_profile", None)
        if not emp or emp.company_id != getattr(context.company, "id", None):
            return ToolResult(success=True, tool=self.name, data=[], message="No employee profile is linked to your company account.")
        slips = list(
            Payslip.objects.filter(employee=emp, company=context.company, status__in=["Generated", "Issued"])
            .select_related("payroll_run__cycle")
            .order_by("-created_at")[:5]
        )
        if not slips:
            return ToolResult(success=True, tool=self.name, data=[], message="No payslips have been generated for your account yet.")
        data = [
            {
                "period": s.payroll_run.cycle.period_label if s.payroll_run_id else str(s.period_start),
                "basic_salary": float(s.basic_salary),
                "gross_salary": float(s.gross_salary),
                "total_deductions": float(s.total_deductions),
                "net_salary": float(s.net_salary),
                "status": s.status,
            }
            for s in slips
        ]
        latest = data[0]
        return ToolResult(
            success=True,
            tool=self.name,
            data=data,
            message=f"Your latest payslip ({latest['period']}): Net ₹{latest['net_salary']:,.2f} (Gross ₹{latest['gross_salary']:,.2f}, Deductions ₹{latest['total_deductions']:,.2f}).",
        )


class MyAssetsTool(BaseTool):
    name = "my_assets"
    description = (
        "Returns ONLY hardware/equipment assets currently assigned to the logged-in user. "
        "Use for questions like 'What assets do I have?' or 'Which laptop is assigned to me?'."
    )
    required_permissions = ()

    def execute(self, context: ToolContext, **kwargs) -> ToolResult:
        emp = getattr(context.user, "employee_profile", None)
        if not emp or emp.company_id != getattr(context.company, "id", None):
            return ToolResult(success=True, tool=self.name, data=[], message="No employee profile is linked to your company account.")
        assignments = list(
            AssetAssignment.objects.filter(employee=emp, company=context.company, returned_date__isnull=True)
            .select_related("asset", "asset__category")
        )
        if not assignments:
            return ToolResult(success=True, tool=self.name, data=[], message="You have no company assets currently assigned.")
        data = [
            {
                "asset_tag": a.asset.asset_tag,
                "name": a.asset.name,
                "category": a.asset.category.name if a.asset.category else "",
                "assigned_date": str(a.assigned_date),
            }
            for a in assignments
        ]
        names = [f"{d['name']} ({d['asset_tag']})" for d in data]
        return ToolResult(success=True, tool=self.name, data=data, message="Your assigned assets: " + ", ".join(names) + ".")


class MyAttendanceTool(BaseTool):
    name = "my_attendance"
    description = (
        "Returns ONLY the currently logged-in user's personal attendance summary for the current month. "
        "Use for questions like 'How many days have I been absent this month?' or 'Show my attendance'."
    )
    required_permissions = ()

    def execute(self, context: ToolContext, **kwargs) -> ToolResult:
        emp = getattr(context.user, "employee_profile", None)
        if not emp or emp.company_id != getattr(context.company, "id", None):
            return ToolResult(success=True, tool=self.name, data={}, message="No employee profile is linked to your company account.")
        today = timezone.localdate()
        qs = Attendance.objects.filter(
            employee=emp,
            employee__company=context.company,
            date__year=today.year,
            date__month=today.month,
            is_active=True,
        )
        present = qs.filter(status=AttendanceStatus.PRESENT).count()
        absent = qs.filter(status=AttendanceStatus.ABSENT).count()
        half_day = qs.filter(status=AttendanceStatus.HALF_DAY).count()
        late = qs.filter(late_minutes__gt=0).count()
        data = {"month": today.month, "year": today.year, "present_days": present, "absent_days": absent, "half_days": half_day, "late_days": late}
        return ToolResult(
            success=True,
            tool=self.name,
            data=data,
            message=f"Your attendance for {today.strftime('%B %Y')}: {present} present, {absent} absent, {half_day} half-day(s), {late} late arrival(s).",
        )
