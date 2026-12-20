from django.shortcuts import get_object_or_404
from django.core.exceptions import ValidationError as DjangoValidationError

from rest_framework import (
    generics,
    permissions,
    status,
)

from rest_framework.response import Response
from rest_framework.exceptions import ValidationError as DRFValidationError

from .models import (
    LeaveBalance,
    LeaveRequest,
    LeaveType,
)
from employees.models import Employee
from accounts.permissions import HasLeaveApprovePermission, HasLeaveRejectPermission
from core.utils import get_user_company
from notifications.models import NotificationType
from notifications.services import NotificationService

from .serializers import (
    LeaveBalanceSerializer,
    LeaveRequestCreateSerializer,
    LeaveRequestDetailSerializer,
    LeaveTypeSerializer,
    ApproveLeaveSerializer,
    RejectLeaveSerializer,
    CancelLeaveSerializer,
)

from .services import LeaveService
from .pagination import LeavePagination


# ==========================================================
# HELPER — converts Django ValidationError → DRF 400
# ==========================================================

def _raise_drf(exc):
    """
    Convert django.core.exceptions.ValidationError
    into a DRF ValidationError so the API returns
    HTTP 400 instead of 500.
    """
    raise DRFValidationError(
        detail=exc.message_dict
        if hasattr(exc, "message_dict")
        else exc.messages,
    )


# ==========================================================
# APPLY LEAVE API
# ==========================================================

class LeaveRequestCreateAPIView(
    generics.GenericAPIView,
):
    """
    Apply for leave.
    """

    serializer_class = (
        LeaveRequestCreateSerializer
    )

    permission_classes = (
        permissions.IsAuthenticated,
    )

    def post(
        self,
        request,
        *args,
        **kwargs,
    ):
        if request.user.role is not None and not request.user.has_perm_code("leave.create"):
            return Response(
                {"error": "You do not have permission to apply for leave."},
                status=status.HTTP_403_FORBIDDEN,
            )

        serializer = self.get_serializer(
            data=request.data,
        )

        serializer.is_valid(
            raise_exception=True,
        )

        company = get_user_company(request.user)
        employee = getattr(request.user, "employee_profile", None)
        if not employee and company:
            employee = Employee.objects.filter(company=company, is_active=True).first()

        if not employee:
            return Response(
                {"error": "No active employee profile found in this company to apply for leave."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        service = LeaveService(
            employee=employee,
        )

        try:
            leave_request = service.apply_leave(
                leave_type=serializer.validated_data["leave_type"],
                start_date=serializer.validated_data["start_date"],
                end_date=serializer.validated_data["end_date"],
                is_half_day=serializer.validated_data.get("is_half_day", False),
                reason=serializer.validated_data.get("reason", ""),
            )
        except DjangoValidationError as exc:
            _raise_drf(exc)
        except Exception as exc:
            return Response(
                {"error": str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            from accounts.models import User
            notif_svc = NotificationService(company=employee.company)
            approvers = User.objects.filter(company=employee.company, is_active=True).select_related("role")
            for approver in approvers:
                if approver.id != request.user.id and approver.has_perm_code("leave.approve"):
                    notif_svc.send_notification(
                        recipient=approver,
                        sender=request.user,
                        title="New Leave Request",
                        message=f"{employee.full_name} requested {leave_request.total_days} day(s) of {leave_request.leave_type.leave_name}.",
                        notification_type=NotificationType.LEAVE_REQUEST,
                        link="/leave",
                    )
        except Exception:
            pass

        return Response(
            {
                "message":
                "Leave request submitted successfully.",

                "leave_request":
                LeaveRequestDetailSerializer(
                    leave_request,
                ).data,
            },
            status=status.HTTP_201_CREATED,
        )
    

# ==========================================================
# EMPLOYEE LEAVE REQUEST LIST API
# ==========================================================

class LeaveRequestListAPIView(
    generics.ListAPIView,
):
    """
    List all leave requests
    of the logged-in employee.
    """

    serializer_class = (
        LeaveRequestDetailSerializer
    )

    permission_classes = (
        permissions.IsAuthenticated,
    )

    pagination_class = (
        LeavePagination
    )

    def get_queryset(self):
        user = self.request.user
        role_code = (getattr(user.role, "role_code", "") if hasattr(user, "role") and user.role else "").upper()
        is_admin_or_hr = (
            user.is_superuser
            or user.is_staff
            or role_code in {"ADMIN", "OWNER"}
            or user.has_perm_code("leave.view")
            or user.has_perm_code("leave.approve")
        )

        qs = LeaveRequest.objects.select_related(
            "employee",
            "company",
            "leave_type",
            "approved_by",
        ).order_by("-created_at")

        company = get_user_company(user)
        if company:
            if is_admin_or_hr:
                return qs.filter(company=company)
            emp_profile = getattr(user, "employee_profile", None)
            if emp_profile:
                return qs.filter(employee=emp_profile, company=company)
            return qs.none()

        if user.is_superuser:
            return qs

        return qs.none()
    

# ==========================================================
# LEAVE REQUEST DETAIL API
# ==========================================================

class LeaveRequestRetrieveAPIView(
    generics.RetrieveAPIView,
):
    """
    Retrieve details of a leave request.
    """

    serializer_class = (
        LeaveRequestDetailSerializer
    )

    permission_classes = (
        permissions.IsAuthenticated,
    )

    def get_queryset(self):
        user = self.request.user
        role_code = (getattr(user.role, "role_code", "") if hasattr(user, "role") and user.role else "").upper()
        is_admin_or_hr = (
            user.is_superuser
            or user.is_staff
            or role_code in {"ADMIN", "OWNER"}
            or user.has_perm_code("leave.view")
            or user.has_perm_code("leave.approve")
        )

        qs = LeaveRequest.objects.select_related(
            "employee",
            "company",
            "leave_type",
            "approved_by",
        )

        company = get_user_company(user)
        if company:
            if is_admin_or_hr:
                return qs.filter(company=company)
            emp_profile = getattr(user, "employee_profile", None)
            if emp_profile:
                return qs.filter(employee=emp_profile, company=company)
            return qs.none()

        if user.is_superuser:
            return qs

        return qs.none()
    

# ==========================================================
# APPROVE LEAVE API
# ==========================================================

class ApproveLeaveAPIView(
    generics.GenericAPIView,
):
    """
    Approve a leave request.
    """

    serializer_class = (
        ApproveLeaveSerializer
    )

    permission_classes = (
        permissions.IsAuthenticated,
        HasLeaveApprovePermission,
    )

    def post(
        self,
        request,
        pk,
        *args,
        **kwargs,
    ):
        serializer = self.get_serializer(
            data=request.data,
        )

        serializer.is_valid(
            raise_exception=True,
        )

        company = get_user_company(request.user)
        leave_request = get_object_or_404(
            LeaveRequest.objects.select_related(
                "employee",
                "employee__user_account",
                "leave_type",
                "company",
            ),
            pk=pk,
            company=company,
        )

        role_code = (getattr(getattr(request.user, "role", None), "role_code", "") or "").upper()
        is_top_admin = request.user.is_superuser or request.user.is_staff or role_code in {"ADMIN", "OWNER"}
        if not is_top_admin and leave_request.employee.user_account_id == request.user.id:
            return Response(
                {"error": "You cannot approve your own leave request."},
                status=status.HTTP_403_FORBIDDEN,
            )

        service = LeaveService(
            employee=leave_request.employee,
        )

        try:
            leave_request = service.approve_leave(
                leave_request=leave_request,
                approved_by=request.user,
                approval_reason=serializer.validated_data[
                    "approval_reason"
                ],
            )
        except DjangoValidationError as exc:
            _raise_drf(exc)

        try:
            if leave_request.employee.user_account:
                NotificationService(company=company).send_notification(
                    recipient=leave_request.employee.user_account,
                    sender=request.user,
                    title="Leave Request Approved",
                    message=f"Your {leave_request.leave_type.leave_name} request ({leave_request.start_date} to {leave_request.end_date}) was approved.",
                    notification_type=NotificationType.LEAVE_APPROVAL,
                    link="/leave",
                )
        except Exception:
            pass

        return Response(
            {
                "message":
                "Leave request approved successfully.",

                "leave_request":
                LeaveRequestDetailSerializer(
                    leave_request,
                ).data,
            },
            status=status.HTTP_200_OK,
        )
    

# ==========================================================
# REJECT LEAVE API
# ==========================================================

class RejectLeaveAPIView(
    generics.GenericAPIView,
):
    """
    Reject a leave request.
    """

    serializer_class = (
        RejectLeaveSerializer
    )

    permission_classes = (
        permissions.IsAuthenticated,
        HasLeaveRejectPermission,
    )

    def post(
        self,
        request,
        pk,
        *args,
        **kwargs,
    ):
        serializer = self.get_serializer(
            data=request.data,
        )

        serializer.is_valid(
            raise_exception=True,
        )

        company = get_user_company(request.user)
        leave_request = get_object_or_404(
            LeaveRequest.objects.select_related(
                "employee",
                "employee__user_account",
                "leave_type",
                "company",
            ),
            pk=pk,
            company=company,
        )

        role_code = (getattr(getattr(request.user, "role", None), "role_code", "") or "").upper()
        is_top_admin = request.user.is_superuser or request.user.is_staff or role_code in {"ADMIN", "OWNER"}
        if not is_top_admin and leave_request.employee.user_account_id == request.user.id:
            return Response(
                {"error": "You cannot reject your own leave request."},
                status=status.HTTP_403_FORBIDDEN,
            )

        service = LeaveService(
            employee=leave_request.employee,
        )

        try:
            leave_request = service.reject_leave(
                leave_request=leave_request,
                approved_by=request.user,
                approval_reason=serializer.validated_data[
                    "approval_reason"
                ],
            )
        except DjangoValidationError as exc:
            _raise_drf(exc)

        try:
            if leave_request.employee.user_account:
                NotificationService(company=company).send_notification(
                    recipient=leave_request.employee.user_account,
                    sender=request.user,
                    title="Leave Request Rejected",
                    message=f"Your {leave_request.leave_type.leave_name} request ({leave_request.start_date} to {leave_request.end_date}) was rejected.",
                    notification_type=NotificationType.LEAVE_REJECTION,
                    link="/leave",
                )
        except Exception:
            pass

        return Response(
            {
                "message":
                "Leave request rejected successfully.",
                "leave_request":
                LeaveRequestDetailSerializer(
                    leave_request,
                ).data,
            },
            status=status.HTTP_200_OK,
        )
    

# ==========================================================
# CANCEL LEAVE API
# ==========================================================

class CancelLeaveAPIView(
    generics.GenericAPIView,
):
    """
    Cancel a leave request.
    """

    serializer_class = (
        CancelLeaveSerializer
    )

    permission_classes = (
        permissions.IsAuthenticated,
    )

    def post(
        self,
        request,
        pk,
        *args,
        **kwargs,
    ):
        if request.user.role is not None and not request.user.has_perm_code("leave.cancel"):
            return Response(
                {"error": "You do not have permission to cancel leave requests."},
                status=status.HTTP_403_FORBIDDEN,
            )

        serializer = self.get_serializer(
            data=request.data,
        )

        serializer.is_valid(
            raise_exception=True,
        )

        company = get_user_company(request.user)
        leave_request = get_object_or_404(
            LeaveRequest.objects.select_related(
                "employee",
                "leave_type",
                "company",
            ),
            pk=pk,
            company=company,
        )

        own_emp = getattr(request.user, "employee_profile", None)
        can_manage_leave = request.user.has_perm_code("leave.approve")
        if not can_manage_leave and (not own_emp or leave_request.employee_id != own_emp.id):
            return Response(
                {"error": "You can only cancel your own leave requests."},
                status=status.HTTP_403_FORBIDDEN,
            )

        service = LeaveService(
            employee=leave_request.employee,
        )

        try:
            leave_request = service.cancel_leave(
                leave_request=leave_request,
                remarks=serializer.validated_data[
                    "remarks"
                ],
            )
        except DjangoValidationError as exc:
            _raise_drf(exc)

        return Response(
            {
                "message":
                "Leave request cancelled successfully.",

                "leave_request":
                LeaveRequestDetailSerializer(
                    leave_request,
                ).data,
            },
            status=status.HTTP_200_OK,
        )


# ==========================================================
# LEAVE TYPE LIST API
# ==========================================================

class LeaveTypeListAPIView(generics.ListAPIView):
    """
    List active leave policies.
    """
    serializer_class = LeaveTypeSerializer
    permission_classes = (permissions.IsAuthenticated,)

    def get_queryset(self):
        from django.db.models import Q
        user = self.request.user
        company = get_user_company(user)
        qs = LeaveType.objects.filter(is_active=True)
        if company:
            return qs.filter(Q(company=company) | Q(company__isnull=True))
        if user.is_superuser:
            return qs
        return qs.filter(company__isnull=True)


# ==========================================================
# LEAVE BALANCE LIST API
# ==========================================================

class LeaveBalanceListAPIView(generics.ListAPIView):
    """
    List employee leave balances.
    """
    serializer_class = LeaveBalanceSerializer
    permission_classes = (permissions.IsAuthenticated,)

    def get_queryset(self):
        user = self.request.user
        role_code = (getattr(user.role, "role_code", "") if hasattr(user, "role") and user.role else "").upper()
        is_admin_or_hr = (
            user.is_superuser
            or user.is_staff
            or role_code in {"ADMIN", "OWNER"}
            or user.has_perm_code("leave.view")
            or user.has_perm_code("leave.approve")
        )

        qs = LeaveBalance.objects.select_related(
            "employee",
            "leave_type",
            "company",
        ).order_by("-year", "leave_type__leave_name")

        company = get_user_company(user)
        if company:
            if is_admin_or_hr:
                return qs.filter(company=company)
            emp_profile = getattr(user, "employee_profile", None)
            if emp_profile:
                return qs.filter(employee=emp_profile, company=company)
            return qs.none()

        if user.is_superuser:
            return qs

        return qs.none()