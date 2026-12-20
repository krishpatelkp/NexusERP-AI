from rest_framework import status
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated, AllowAny

from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.exceptions import TokenError

from django.conf import settings
from django.contrib.auth import authenticate
from django.core.signing import TimestampSigner
from django.shortcuts import get_object_or_404

from .models import User, Role, Permission
from .permissions import HasSettingsPermissionsPermission
from .serializers import (
    RegisterSerializer,
    LoginSerializer,
    UserProfileSerializer,
    UpdateProfileSerializer,
    ChangePasswordSerializer,
    ForgotPasswordSerializer,
    ResetPasswordSerializer,
    PermissionSerializer,
    RoleSerializer,
    WorkspaceUserCreateSerializer,
)
from core.utils import get_user_company


# ─────────────────────────────────────────
# HELPER FUNCTION
# ─────────────────────────────────────────

def get_tokens_for_user(user):
    """
    Generate JWT access and refresh tokens for a user.
    Called after successful register or login.
    """
    refresh = RefreshToken.for_user(user)

    return {
        "refresh": str(refresh),
        "access": str(refresh.access_token),
    }


# ─────────────────────────────────────────
# REGISTER VIEW
# ─────────────────────────────────────────

class RegisterView(APIView):
    """
    POST /api/auth/register/
    Creates a new user account.
    No authentication required.
    """

    permission_classes = [AllowAny]

    def post(self, request):

        serializer = RegisterSerializer(data=request.data)

        if serializer.is_valid():
            user = serializer.save()
            tokens = get_tokens_for_user(user)

            return Response(
                {
                    "message": "Account created successfully.",
                    "user": UserProfileSerializer(user).data,
                    "tokens": tokens,
                },
                status=status.HTTP_201_CREATED,
            )

        return Response(
            serializer.errors,
            status=status.HTTP_400_BAD_REQUEST,
        )


# ─────────────────────────────────────────
# LOGIN VIEW
# ─────────────────────────────────────────

class LoginView(APIView):
    """
    POST /api/auth/login/
    Authenticates user and returns JWT tokens.
    No authentication required.
    """

    permission_classes = [AllowAny]

    def post(self, request):

        serializer = LoginSerializer(data=request.data)

        if serializer.is_valid():

            email = serializer.validated_data["email"]
            password = serializer.validated_data["password"]

            user = authenticate(
                request=request,
                username=email,
                password=password,
            )

            if user is None:
                return Response(
                    {"error": "Invalid email or password."},
                    status=status.HTTP_401_UNAUTHORIZED,
                )

            if not user.is_active:
                return Response(
                    {"error": "Your account has been deactivated."},
                    status=status.HTTP_403_FORBIDDEN,
                )

            tokens = get_tokens_for_user(user)

            return Response(
                {
                    "message": "Login successful.",
                    "user": UserProfileSerializer(user).data,
                    "tokens": tokens,
                },
                status=status.HTTP_200_OK,
            )

        return Response(
            serializer.errors,
            status=status.HTTP_400_BAD_REQUEST,
        )


# ─────────────────────────────────────────
# LOGOUT VIEW
# ─────────────────────────────────────────

class LogoutView(APIView):
    """
    POST /api/auth/logout/
    Blacklists the refresh token so it cannot be used again.
    User must be authenticated to logout.
    """

    permission_classes = [IsAuthenticated]

    def post(self, request):

        refresh_token = request.data.get("refresh")

        if not refresh_token:
            return Response(
                {"error": "Refresh token is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            token = RefreshToken(refresh_token)
            token.blacklist()

            return Response(
                {"message": "Logged out successfully."},
                status=status.HTTP_200_OK,
            )

        except TokenError:
            return Response(
                {"error": "Invalid or expired token."},
                status=status.HTTP_400_BAD_REQUEST,
            )


# ─────────────────────────────────────────
# CURRENT USER VIEW
# ─────────────────────────────────────────

class MeView(APIView):
    """
    GET /api/auth/me/
    Returns the currently logged-in user's profile.
    Authentication required.
    """

    permission_classes = [IsAuthenticated]

    def get(self, request):

        serializer = UserProfileSerializer(request.user)

        return Response(
            serializer.data,
            status=status.HTTP_200_OK,
        )


# ─────────────────────────────────────────
# UPDATE PROFILE VIEW
# ─────────────────────────────────────────

class UpdateProfileView(APIView):
    """
    PUT /api/auth/me/update/
    Allows logged-in user to update username and phone number.
    Authentication required.
    """

    permission_classes = [IsAuthenticated]

    def put(self, request):

        serializer = UpdateProfileSerializer(
            request.user,
            data=request.data,
            partial=True,
            context={"request": request},
        )

        if serializer.is_valid():
            serializer.save()

            return Response(
                {
                    "message": "Profile updated successfully.",
                    "user": UserProfileSerializer(request.user).data,
                },
                status=status.HTTP_200_OK,
            )

        return Response(
            serializer.errors,
            status=status.HTTP_400_BAD_REQUEST,
        )

    def patch(self, request):
        return self.put(request)


# ─────────────────────────────────────────
# CHANGE PASSWORD VIEW
# ─────────────────────────────────────────

class ChangePasswordView(APIView):
    """
    POST /api/auth/change-password/
    Allows logged-in user to change their password.
    Requires old password for verification.
    Authentication required.
    """

    permission_classes = [IsAuthenticated]

    def post(self, request):

        serializer = ChangePasswordSerializer(data=request.data)

        if serializer.is_valid():

            user = request.user

            if not user.check_password(
                serializer.validated_data["old_password"]
            ):
                return Response(
                    {"error": "Old password is incorrect."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            user.set_password(
                serializer.validated_data["new_password"]
            )
            user.save()

            return Response(
                {"message": "Password changed successfully."},
                status=status.HTTP_200_OK,
            )

        return Response(
            serializer.errors,
            status=status.HTTP_400_BAD_REQUEST,
        )


# ─────────────────────────────────────────
# FORGOT PASSWORD VIEW
# ─────────────────────────────────────────

class ForgotPasswordView(APIView):
    """
    POST /api/auth/forgot-password/
    Accepts an email address and generates a scoped, single-use reset token.
    Never exposes a live JWT access token.
    """

    permission_classes = [AllowAny]

    def post(self, request):

        serializer = ForgotPasswordSerializer(data=request.data)

        if serializer.is_valid():

            email = serializer.validated_data["email"]

            try:
                user = User.objects.get(email=email)
                signer = TimestampSigner(salt="password-reset")
                reset_token = signer.sign(f"{user.pk}:{user.password[-12:]}")

                payload = {"message": "If this email exists, a reset link has been sent."}
                if settings.DEBUG:
                    payload["reset_token"] = reset_token

                return Response(payload, status=status.HTTP_200_OK)

            except User.DoesNotExist:
                return Response(
                    {"message": "If this email exists, a reset link has been sent."},
                    status=status.HTTP_200_OK,
                )

        return Response(
            serializer.errors,
            status=status.HTTP_400_BAD_REQUEST,
        )


# ─────────────────────────────────────────
# RESET PASSWORD VIEW
# ─────────────────────────────────────────

class ResetPasswordView(APIView):
    """
    POST /api/auth/reset-password/
    Accepts scoped reset token and new password.
    Verifies the token signature, 15-minute expiry, and single-use password hash binding.
    """

    permission_classes = [AllowAny]

    def post(self, request):

        serializer = ResetPasswordSerializer(data=request.data)

        if serializer.is_valid():

            token_string = serializer.validated_data["token"]

            try:
                signer = TimestampSigner(salt="password-reset")
                raw_value = signer.unsign(token_string, max_age=900)
                user_id_str, pwd_sig = raw_value.split(":", 1)
                user = User.objects.get(id=int(user_id_str))

                if user.password[-12:] != pwd_sig:
                    raise ValueError("Reset token already used.")

                user.set_password(
                    serializer.validated_data["new_password"]
                )
                user.save()

                return Response(
                    {"message": "Password reset successfully."},
                    status=status.HTTP_200_OK,
                )

            except Exception:
                return Response(
                    {"error": "Invalid or expired token."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        return Response(
            serializer.errors,
            status=status.HTTP_400_BAD_REQUEST,
        )


# ─────────────────────────────────────────
# ROLES, PERMISSIONS & WORKSPACE USERS
# ─────────────────────────────────────────

class PermissionListView(APIView):
    """GET /api/auth/permissions/ — List all available system permission codes."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        from .bootstrap import ensure_permissions_seeded
        ensure_permissions_seeded()
        perms = Permission.objects.filter(is_active=True).order_by("permission_code")
        return Response(PermissionSerializer(perms, many=True).data, status=status.HTTP_200_OK)


class RoleListCreateView(APIView):
    """GET/POST /api/auth/roles/ — List or create company roles (including custom roles)."""

    def get_permissions(self):
        if self.request.method == "POST":
            return [IsAuthenticated(), HasSettingsPermissionsPermission()]
        return [IsAuthenticated()]

    def get(self, request):
        company = get_user_company(request.user)
        roles = Role.objects.filter(company=company, is_active=True).order_by("role_name")
        return Response(RoleSerializer(roles, many=True).data, status=status.HTTP_200_OK)

    def post(self, request):
        company = get_user_company(request.user)
        serializer = RoleSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        role = serializer.save(company=company)
        return Response(RoleSerializer(role).data, status=status.HTTP_201_CREATED)


class RoleDetailView(APIView):
    """GET/PATCH/DELETE /api/auth/roles/<pk>/ — Inspect, update, or deactivate a company role."""

    def get_permissions(self):
        if self.request.method in ("PUT", "PATCH", "DELETE"):
            return [IsAuthenticated(), HasSettingsPermissionsPermission()]
        return [IsAuthenticated()]

    def _get_role(self, request, pk):
        company = get_user_company(request.user)
        return get_object_or_404(Role, pk=pk, company=company)

    def get(self, request, pk):
        role = self._get_role(request, pk)
        return Response(RoleSerializer(role).data, status=status.HTTP_200_OK)

    def patch(self, request, pk):
        role = self._get_role(request, pk)
        serializer = RoleSerializer(role, data=request.data, partial=True, context={"request": request})
        serializer.is_valid(raise_exception=True)
        role = serializer.save()
        return Response(RoleSerializer(role).data, status=status.HTTP_200_OK)

    def delete(self, request, pk):
        role = self._get_role(request, pk)
        if role.role_code == "ADMIN":
            return Response({"error": "The primary ADMIN role cannot be deleted."}, status=status.HTTP_400_BAD_REQUEST)
        role.is_active = False
        role.save(update_fields=["is_active"])
        return Response({"message": "Role deactivated."}, status=status.HTTP_200_OK)


class WorkspaceUserListCreateView(APIView):
    """GET/POST /api/auth/users/ — List company users or create a user with a specific role."""

    permission_classes = [IsAuthenticated, HasSettingsPermissionsPermission]

    def get(self, request):
        company = get_user_company(request.user)
        users = User.objects.filter(company=company).select_related("role", "company", "employee_profile").order_by("email")
        return Response(UserProfileSerializer(users, many=True).data, status=status.HTTP_200_OK)

    def post(self, request):
        company = get_user_company(request.user)
        serializer = WorkspaceUserCreateSerializer(data=request.data, context={"company": company})
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        emp = data.get("_employee")
        user = User.objects.create_user(
            email=data["email"],
            username=data["username"],
            password=data["password"],
            phone_number=data.get("phone_number", ""),
            company=company,
            role=data["role"],
            is_verified=True,
        )
        if emp:
            emp.user_account = user
            emp.save(update_fields=["user_account", "updated_at"])
        return Response(UserProfileSerializer(user).data, status=status.HTTP_201_CREATED)
