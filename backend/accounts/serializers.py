# React sends JSON  →  Serializer validates it  →  Django saves to DB
# Django fetches DB  →  Serializer converts it  →  React gets JSON

# It's the translator between your API and your database.

from rest_framework import serializers
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError

from .models import User, Role, Permission, RolePermission
from company.models import Company


# ─────────────────────────────────────────
# REGISTER SERIALIZER
# ─────────────────────────────────────────

class RegisterSerializer(serializers.ModelSerializer):
    """
    Handles new user registration.
    Validates email, username, password strength and confirmation.
    """

    password = serializers.CharField(
        write_only=True,
        required=True,
    )

    confirm_password = serializers.CharField(
        write_only=True,
        required=True,
    )

    company_name = serializers.CharField(
        write_only=True,
        required=False,
        allow_blank=True,
    )

    class Meta:
        model = User
        fields = (
            "email",
            "username",
            "phone_number",
            "password",
            "confirm_password",
            "company_name",
            "company",
            "role",
        )

    def validate_email(self, value):
        """
        Check that the email is not already registered.
        """
        if User.objects.filter(email=value).exists():
            raise serializers.ValidationError(
                "A user with this email already exists."
            )
        return value

    def validate_username(self, value):
        """
        Check that the username is not already taken.
        Enforce minimum length and allowed characters.
        """
        if User.objects.filter(username=value).exists():
            raise serializers.ValidationError(
                "This username is already taken."
            )
        if len(value) < 5:
            raise serializers.ValidationError(
                "Username must be at least 5 characters."
            )
        if not value.replace("_", "").isalnum():
            raise serializers.ValidationError(
                "Username can only contain letters, numbers, and underscores."
            )
        return value

    def validate(self, attrs):
        """
        Cross-field validation.
        Check passwords match and meet Django's password rules.
        """
        if attrs["password"] != attrs["confirm_password"]:
            raise serializers.ValidationError(
                {"confirm_password": "Passwords do not match."}
            )

        try:
            validate_password(attrs["password"])
        except ValidationError as e:
            raise serializers.ValidationError(
                {"password": list(e.messages)}
            )

        return attrs

    def create(self, validated_data):
        """
        Remove confirm_password before saving.
        Auto-create company and bootstrap full Admin workspace with
        departments, designations, shift, leave policies, and founder profile.
        """
        import uuid
        from .bootstrap import bootstrap_workspace

        validated_data.pop("confirm_password")
        company_name = validated_data.pop("company_name", None)
        company = validated_data.get("company", None)
        role = validated_data.get("role", None)

        if not company:
            clean_name = (company_name or "").strip()
            if not clean_name:
                clean_name = f"{validated_data['username'].capitalize()}'s Workspace"

            code = (clean_name[:3].upper() + uuid.uuid4().hex[:5].upper())
            phone = validated_data.get("phone_number") or f"+919{uuid.uuid4().hex[:9]}"
            comp_email = validated_data["email"]
            if Company.objects.filter(email=comp_email).exists():
                comp_email = f"contact_{uuid.uuid4().hex[:6]}@{clean_name.lower().replace(' ', '')}.com"

            company = Company.objects.filter(company_name__iexact=clean_name).first()
            if not company:
                company = Company.objects.create(
                    company_name=clean_name,
                    company_code=code,
                    email=comp_email,
                    phone_number=phone[:15],
                    address="Company Headquarters",
                    city="Mumbai",
                    state="Maharashtra",
                    postal_code="400001",
                )

        if not role:
            role = Role.objects.filter(company=company, role_code="ADMIN").first()
            if not role:
                role = Role.objects.create(
                    company=company,
                    role_name="Admin",
                    role_code="ADMIN",
                    description="Company Owner & System Administrator",
                    is_active=True,
                )

        user = User.objects.create_user(
            email=validated_data["email"],
            password=validated_data["password"],
            username=validated_data["username"],
            phone_number=validated_data.get("phone_number", ""),
            company=company,
            role=role,
            is_staff=True,
        )

        # Bootstrap complete company workspace: departments, designations, shifts, leave types, founder employee
        bootstrap_workspace(company=company, user=user)

        return user



# ─────────────────────────────────────────
# LOGIN SERIALIZER
# ─────────────────────────────────────────

class LoginSerializer(serializers.Serializer):
    """
    Handles user login.
    Accepts email and password.
    Does NOT inherit ModelSerializer because
    we are not creating or updating a model here.
    """

    email = serializers.EmailField(required=True)

    password = serializers.CharField(
        required=True,
        write_only=True,
    )


# ─────────────────────────────────────────
# USER PROFILE SERIALIZER
# ─────────────────────────────────────────

class UserProfileSerializer(serializers.ModelSerializer):
    """
    Returns current logged-in user's data.
    Used for GET /api/auth/me/
    All fields are read only — this serializer
    never writes to the database.
    """

    company_name = serializers.CharField(
        source="company.company_name",
        read_only=True,
        allow_null=True,
        default=None,
    )

    role_name = serializers.CharField(
        source="role.role_name",
        read_only=True,
        allow_null=True,
        default=None,
    )

    role_code = serializers.CharField(
        source="role.role_code",
        read_only=True,
        allow_null=True,
        default=None,
    )

    employee_id = serializers.IntegerField(
        source="employee_profile.id",
        read_only=True,
        allow_null=True,
        default=None,
    )

    employee_code = serializers.CharField(
        source="employee_profile.employee_id",
        read_only=True,
        allow_null=True,
        default=None,
    )

    permissions = serializers.SerializerMethodField()

    authority_rank = serializers.SerializerMethodField()

    def get_authority_rank(self, obj):
        from core.utils import get_user_authority_rank
        return get_user_authority_rank(obj)

    def get_permissions(self, obj):
        if not obj or not obj.is_active:
            return []
        if obj.role is not None and obj.company_id and obj.role.company_id != obj.company_id:
            return []
        role_code = (getattr(getattr(obj, "role", None), "role_code", "") or "").upper()
        role_name = (getattr(getattr(obj, "role", None), "role_name", "") or "").upper()
        if obj.is_superuser or obj.is_staff or role_code in {"ADMIN", "OWNER"} or "ADMIN" in role_name or "OWNER" in role_name:
            return ["*"]
        if not obj.role or not obj.role.is_active:
            return []
        return list(
            obj.role.role_permissions.filter(
                is_active=True,
                permission__is_active=True,
            ).values_list("permission__permission_code", flat=True)
        )

    class Meta:
        model = User
        fields = (
            "id",
            "email",
            "username",
            "phone_number",
            "company",
            "company_name",
            "role",
            "role_name",
            "role_code",
            "employee_id",
            "employee_code",
            "permissions",
            "authority_rank",
            "is_verified",
            "is_active",
            "is_superuser",
            "is_staff",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields


# ─────────────────────────────────────────
# UPDATE PROFILE SERIALIZER
# ─────────────────────────────────────────

class UpdateProfileSerializer(serializers.ModelSerializer):
    """
    Allows user to update their own profile.
    Only username and phone_number can be changed here.
    Email and password have separate endpoints.
    """

    class Meta:
        model = User
        fields = (
            "username",
            "phone_number",
        )

    def validate_username(self, value):
        """
        Make sure new username is not taken by another user.
        Allow keeping the same username.
        """
        user = self.context["request"].user

        if User.objects.filter(username=value).exclude(pk=user.pk).exists():
            raise serializers.ValidationError(
                "This username is already taken."
            )
        if len(value) < 5:
            raise serializers.ValidationError(
                "Username must be at least 5 characters."
            )
        if not value.replace("_", "").isalnum():
            raise serializers.ValidationError(
                "Username can only contain letters, numbers, and underscores."
            )
        return value


# ─────────────────────────────────────────
# CHANGE PASSWORD SERIALIZER
# ─────────────────────────────────────────

class ChangePasswordSerializer(serializers.Serializer):
    """
    Allows logged-in user to change their password.
    Requires old password for security.
    """

    old_password = serializers.CharField(
        required=True,
        write_only=True,
    )

    new_password = serializers.CharField(
        required=True,
        write_only=True,
    )

    confirm_new_password = serializers.CharField(
        required=False,
        write_only=True,
    )

    confirm_password = serializers.CharField(
        required=False,
        write_only=True,
    )

    def validate(self, attrs):
        confirm = attrs.get("confirm_new_password") or attrs.get("confirm_password")
        if not confirm:
            raise serializers.ValidationError(
                {"confirm_new_password": "Confirm password is required."}
            )
        if attrs["new_password"] != confirm:
            raise serializers.ValidationError(
                {"confirm_new_password": "Passwords do not match."}
            )

        try:
            validate_password(attrs["new_password"])
        except ValidationError as e:
            raise serializers.ValidationError(
                {"new_password": list(e.messages)}
            )

        return attrs


# ─────────────────────────────────────────
# FORGOT PASSWORD SERIALIZER
# ─────────────────────────────────────────

class ForgotPasswordSerializer(serializers.Serializer):
    """
    Accepts email address.
    The view will send a password reset email if the address exists.
    We do not confirm whether the email exists in the response
    for security reasons.
    """

    email = serializers.EmailField(required=True)


# ─────────────────────────────────────────
# RESET PASSWORD SERIALIZER
# ─────────────────────────────────────────

class ResetPasswordSerializer(serializers.Serializer):
    """
    Accepts the reset token and the new password.
    Token comes from the reset email link.
    """

    token = serializers.CharField(required=True)

    new_password = serializers.CharField(
        required=True,
        write_only=True,
    )

    confirm_new_password = serializers.CharField(
        required=True,
        write_only=True,
    )

    def validate(self, attrs):
        if attrs["new_password"] != attrs["confirm_new_password"]:
            raise serializers.ValidationError(
                {"confirm_new_password": "Passwords do not match."}
            )

        try:
            validate_password(attrs["new_password"])
        except ValidationError as e:
            raise serializers.ValidationError(
                {"new_password": list(e.messages)}
            )

        return attrs


class PermissionSerializer(serializers.ModelSerializer):
    """Serializer for the Permission catalog."""

    class Meta:
        model = Permission
        fields = ("id", "permission_name", "permission_code", "description")
        read_only_fields = fields


class RoleSerializer(serializers.ModelSerializer):
    """Read/write serializer for company roles and custom role permissions."""

    permission_codes = serializers.ListField(
        child=serializers.CharField(),
        required=False,
        write_only=True,
    )
    permissions = serializers.SerializerMethodField(read_only=True)

    def get_permissions(self, obj):
        return list(
            obj.role_permissions.filter(
                is_active=True,
                permission__is_active=True,
            ).values_list("permission__permission_code", flat=True)
        )

    class Meta:
        model = Role
        fields = (
            "id",
            "company",
            "role_name",
            "role_code",
            "description",
            "is_active",
            "permissions",
            "permission_codes",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "company", "permissions", "created_at", "updated_at")

    def validate_role_code(self, value):
        code = value.strip().upper()
        if not code:
            raise serializers.ValidationError("Role code cannot be empty.")
        return code

    def validate_role_name(self, value):
        name = value.strip()
        if not name:
            raise serializers.ValidationError("Role name cannot be empty.")
        return name

    def validate(self, attrs):
        request = self.context.get("request")
        company = getattr(request.user, "company", None) if request else None
        role_name = attrs.get("role_name", getattr(self.instance, "role_name", None))
        role_code = attrs.get("role_code", getattr(self.instance, "role_code", None))

        if company:
            qs_name = Role.objects.filter(company=company, role_name__iexact=role_name)
            qs_code = Role.objects.filter(company=company, role_code__iexact=role_code)
            if self.instance:
                qs_name = qs_name.exclude(pk=self.instance.pk)
                qs_code = qs_code.exclude(pk=self.instance.pk)
            if qs_name.exists():
                raise serializers.ValidationError({"role_name": "A role with this name already exists in your company."})
            if qs_code.exists():
                raise serializers.ValidationError({"role_code": "A role with this code already exists in your company."})
        return attrs

    def _sync_permissions(self, role, perm_codes):
        if perm_codes is None:
            return
        normalized = {c.strip().lower() for c in perm_codes if c and c.strip()}
        RolePermission.objects.filter(role=role).update(is_active=False)
        for perm in Permission.objects.filter(permission_code__in=normalized, is_active=True):
            RolePermission.objects.update_or_create(
                role=role,
                permission=perm,
                defaults={"is_active": True},
            )

    def create(self, validated_data):
        perm_codes = validated_data.pop("permission_codes", [])
        role = super().create(validated_data)
        self._sync_permissions(role, perm_codes)
        return role

    def update(self, instance, validated_data):
        perm_codes = validated_data.pop("permission_codes", None)
        role = super().update(instance, validated_data)
        self._sync_permissions(role, perm_codes)
        return role


class WorkspaceUserCreateSerializer(serializers.Serializer):
    """Creates a company user assigned to a company Role and optional Employee profile."""

    email = serializers.EmailField(required=True)
    username = serializers.CharField(required=True, max_length=100)
    password = serializers.CharField(required=True, write_only=True)
    phone_number = serializers.CharField(required=False, allow_blank=True, default="")
    role = serializers.PrimaryKeyRelatedField(queryset=Role.objects.filter(is_active=True), required=True)
    employee_id = serializers.IntegerField(required=False, allow_null=True)

    def validate_email(self, value):
        norm = value.strip().lower()
        if User.objects.filter(email=norm).exists():
            raise serializers.ValidationError("An account with this email already exists.")
        return norm

    def validate_username(self, value):
        norm = value.strip()
        if User.objects.filter(username=norm).exists():
            raise serializers.ValidationError("This username is already taken.")
        return norm

    def validate_password(self, value):
        validate_password(value)
        return value

    def validate(self, attrs):
        company = self.context.get("company")
        role = attrs["role"]
        if not company or role.company_id != company.id:
            raise serializers.ValidationError({"role": "Selected role does not belong to your company."})
        emp_id = attrs.get("employee_id")
        if emp_id is not None:
            from employees.models import Employee
            emp = Employee.objects.filter(pk=emp_id, company=company, is_active=True).first()
            if not emp:
                raise serializers.ValidationError({"employee_id": "Employee not found in your company."})
            if emp.user_account_id is not None:
                raise serializers.ValidationError({"employee_id": "This employee already has a linked user account."})
            attrs["_employee"] = emp
        return attrs