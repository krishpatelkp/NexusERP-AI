"""
==========================================================
NexusERP-AI  |  data_exchange  |  views.py
==========================================================

API endpoints for Data Exchange Framework.

Responsibilities:
  - Validate requests via Serializers
  - Call Services for business logic
  - Return structured JSON responses or file downloads
  - Handle exceptions gracefully
==========================================================
"""

from datetime import datetime, date
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status, permissions
from django.http import HttpResponse

from accounts.permissions import HasEmployeeImportPermission
from core.utils import get_user_company
from .serializers import (
    ImportPreviewRequestSerializer,
    ImportConfirmRequestSerializer,
    ExportRequestSerializer,
    ImportLogSerializer,
)
from .services import get_import_service, ImportCancelService
from .templates import ImportTemplateGenerator
from .exporters import get_exporter
from .exceptions import DataExchangeError
from .constants import ImportModule
from .models import ImportLog


class ImportPreviewAPIView(APIView):
    """
    Phase 1: Upload file, read, validate, and return preview.
    """
    permission_classes = [permissions.IsAuthenticated, HasEmployeeImportPermission]
    
    from rest_framework.parsers import MultiPartParser, FormParser
    parser_classes = (MultiPartParser, FormParser)

    def post(self, request, *args, **kwargs):
        serializer = ImportPreviewRequestSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        module = serializer.validated_data["module"]
        file = serializer.validated_data["file"]

        company = get_user_company(request.user)
        try:
            service = get_import_service(module, company, request.user)
            result = service.preview(file)
            return Response(result, status=status.HTTP_200_OK)
        except DataExchangeError as e:
            return Response({"error": e.message, "details": e.to_dict()}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class ImportConfirmAPIView(APIView):
    """
    Phase 2: Confirm import based on log ID.
    """
    permission_classes = [permissions.IsAuthenticated, HasEmployeeImportPermission]

    def post(self, request, *args, **kwargs):
        serializer = ImportConfirmRequestSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        log_id = serializer.validated_data["log_id"]
        company = get_user_company(request.user)

        try:
            log = ImportLog.objects.get(id=log_id, company=company)
            service = get_import_service(log.module, company, request.user)
            result = service.confirm(log_id)
            return Response(result, status=status.HTTP_200_OK)
        except ImportLog.DoesNotExist:
            return Response({"error": "Import log not found."}, status=status.HTTP_404_NOT_FOUND)
        except DataExchangeError as e:
            return Response({"error": e.message, "details": e.to_dict()}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class ImportCancelAPIView(APIView):
    """
    Cancel an import in PREVIEW state.
    """
    permission_classes = [permissions.IsAuthenticated, HasEmployeeImportPermission]

    def post(self, request, log_id, *args, **kwargs):
        company = get_user_company(request.user)
        try:
            service = ImportCancelService(company, request.user)
            result = service.cancel(log_id)
            return Response(result, status=status.HTTP_200_OK)
        except DataExchangeError as e:
            return Response({"error": e.message, "details": e.to_dict()}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class DownloadTemplateAPIView(APIView):
    """
    Download empty template for a module.
    """
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, module, *args, **kwargs):
        if module not in ImportModule.ALL:
            return Response({"error": "Invalid module."}, status=status.HTTP_400_BAD_REQUEST)

        generator = ImportTemplateGenerator(module)
        buffer = generator.generate()

        response = HttpResponse(
            buffer,
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )
        response["Content-Disposition"] = f'attachment; filename="{generator.filename}"'
        return response


class ImportHistoryAPIView(APIView):
    """
    View import history.
    """
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, *args, **kwargs):
        company = get_user_company(request.user)
        logs = ImportLog.objects.filter(company=company).order_by("-started_at")[:50]
        serializer = ImportLogSerializer(logs, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)


class ExportAPIView(APIView):
    """
    Generate and download company-isolated exports.
    Enforces employee.export / reports.export + module read permission.
    """
    permission_classes = [permissions.IsAuthenticated]

    def _has_export_access(self, user, module):
        from .constants import ExportModule
        if not user or not user.is_authenticated:
            return False
        if module == ExportModule.EMPLOYEES:
            return user.has_perm_code("employee.export") or user.has_perm_code("reports.export")
        if not user.has_perm_code("reports.export"):
            return False
        module_view_perms = {
            ExportModule.ATTENDANCE: ("attendance.view",),
            ExportModule.LEAVE: ("leave.view",),
            ExportModule.PAYROLL: ("payroll.view",),
            ExportModule.PAYMENTS: ("payroll.view",),
            ExportModule.INVENTORY: ("inventory.view",),
        }
        required_views = module_view_perms.get(module, ("reports.view",))
        return any(user.has_perm_code(code) for code in required_views)

    def perform_content_negotiation(self, request, force=False):
        """Bypass DRF's ?format= override so ?format=csv/xlsx reaches ExportRequestSerializer."""
        renderers = self.get_renderers()
        return (renderers[0], renderers[0].media_type)

    def get(self, request, *args, **kwargs):
        serializer = ExportRequestSerializer(data=request.query_params)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        module = serializer.validated_data["module"]
        export_format = serializer.validated_data["format"]
        if not self._has_export_access(request.user, module):
            return Response(
                {"error": f"You do not have permission to export {module} data."},
                status=status.HTTP_403_FORBIDDEN,
            )

        company = get_user_company(request.user)
        if not company:
            return Response(
                {"error": "Active company workspace is required for export."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # 1. Get data
        data = self._get_export_data(module, request, company)
        if isinstance(data, Response):
            return data

        columns = self._get_export_columns(module)

        # 2. Export
        try:
            exporter = get_exporter(export_format)
            buffer = exporter.generate(data=data, columns=columns, title=module.title())
            
            response = HttpResponse(buffer, content_type=exporter.content_type)
            filename = f"export_{module}_{datetime.now().strftime('%Y%m%d%H%M')}{exporter.extension}"
            response["Content-Disposition"] = f'attachment; filename="{filename}"'
            
            # Log it
            from .models import ExportLog
            from .constants import ExportStatus
            ExportLog.objects.create(
                company=company,
                exported_by=request.user,
                module=module,
                export_format=export_format,
                status=ExportStatus.COMPLETED,
                total_rows=len(data)
            )
            
            return response

        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    def _get_export_data(self, module, request, company):
        """Fetch data by calling the respective models/services."""
        from .constants import ExportModule
        
        if module == ExportModule.EMPLOYEES:
            from employees.models import Employee
            qs = Employee.objects.filter(company=company).select_related('department', 'designation')
            return [
                {
                    "employee_id": e.employee_id,
                    "first_name": e.first_name,
                    "last_name": e.last_name,
                    "email": e.email,
                    "department": e.department.department_name if e.department else "",
                    "designation": e.designation.designation_name if e.designation else "",
                    "status": e.employee_status,
                } for e in qs
            ]
        
        elif module == ExportModule.ATTENDANCE:
            from attendance.models import Attendance
            month = request.query_params.get("month", date.today().month)
            year = request.query_params.get("year", date.today().year)
            qs = Attendance.objects.filter(employee__company=company, date__month=month, date__year=year).select_related("employee")
            return [
                {
                    "employee_id": a.employee.employee_id,
                    "name": a.employee.full_name,
                    "date": a.date,
                    "status": a.status,
                    "check_in": a.check_in.strftime("%H:%M") if a.check_in else "",
                    "check_out": a.check_out.strftime("%H:%M") if a.check_out else "",
                } for a in qs
            ]
            
        elif module == ExportModule.INVENTORY:
            from inventory.models import Asset
            qs = Asset.objects.filter(company=company).select_related('category')
            return [
                {
                    "asset_tag": a.asset_tag,
                    "name": a.name,
                    "category": a.category.name if a.category else "",
                    "status": a.status,
                    "condition": a.condition,
                } for a in qs
            ]

        elif module == ExportModule.LEAVE:
            from leave_management.models import LeaveRequest
            qs = LeaveRequest.objects.filter(company=company).select_related("employee", "leave_type").order_by("-created_at")
            return [
                {
                    "employee_id": lr.employee.employee_id,
                    "employee_name": lr.employee.full_name,
                    "leave_type": lr.leave_type.leave_name if lr.leave_type else lr.leave_type_snapshot,
                    "start_date": str(lr.start_date),
                    "end_date": str(lr.end_date),
                    "days": str(lr.total_days),
                    "approval_status": lr.approval_status,
                    "leave_status": lr.leave_status,
                } for lr in qs
            ]

        elif module == ExportModule.PAYROLL:
            from payroll.models import Payslip
            qs = Payslip.objects.filter(company=company).select_related("employee", "payroll_run__cycle").order_by("-created_at")
            return [
                {
                    "employee_id": ps.employee.employee_id,
                    "employee_name": ps.employee.full_name,
                    "period": ps.payroll_run.cycle.period_label if ps.payroll_run and ps.payroll_run.cycle else "",
                    "basic_salary": str(ps.basic_salary),
                    "gross_salary": str(ps.gross_salary),
                    "deductions": str(ps.total_deductions),
                    "net_salary": str(ps.net_salary),
                    "lop_days": str(ps.loss_of_pay_days),
                    "status": ps.status,
                } for ps in qs
            ]

        elif module == ExportModule.PAYMENTS:
            from payments.models import Payment
            qs = Payment.objects.filter(company=company).select_related("employee").order_by("-created_at")
            return [
                {
                    "payment_number": p.payment_number,
                    "employee_id": p.employee.employee_id if p.employee else "",
                    "employee_name": p.employee.full_name if p.employee else "",
                    "method": p.payment_method,
                    "amount": str(p.amount),
                    "payment_date": str(p.payment_date) if p.payment_date else "",
                    "status": p.status,
                } for p in qs
            ]

        return []

    def _get_export_columns(self, module):
        from .constants import ExportModule
        if module == ExportModule.EMPLOYEES:
            return ["employee_id", "first_name", "last_name", "email", "department", "designation", "status"]
        if module == ExportModule.ATTENDANCE:
            return ["employee_id", "name", "date", "status", "check_in", "check_out"]
        if module == ExportModule.INVENTORY:
            return ["asset_tag", "name", "category", "status", "condition"]
        if module == ExportModule.LEAVE:
            return ["employee_id", "employee_name", "leave_type", "start_date", "end_date", "days", "approval_status", "leave_status"]
        if module == ExportModule.PAYROLL:
            return ["employee_id", "employee_name", "period", "basic_salary", "gross_salary", "deductions", "net_salary", "lop_days", "status"]
        if module == ExportModule.PAYMENTS:
            return ["payment_number", "employee_id", "employee_name", "method", "amount", "payment_date", "status"]
        return []
