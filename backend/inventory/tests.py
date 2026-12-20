from datetime import date
from django.test import TestCase
from rest_framework.test import APIClient

from accounts.models import User
from company.models import Company
from employees.models import Employee
from inventory.models import AssetCategory, AssetStatus


class InventoryModuleTests(TestCase):
    """Tests for asset creation, assignment, return, double-assign prevention, and retirement."""

    def setUp(self):
        self.client = APIClient()
        resp = self.client.post(
            "/api/auth/register/",
            {
                "company_name": "Asset Corp",
                "email": "ops@assetcorp.io",
                "username": "ops_admin",
                "password": "Password123!",
                "confirm_password": "Password123!",
            },
            format="json",
        )
        self.assertEqual(resp.status_code, 201)
        self.company = Company.objects.get(company_name="Asset Corp")
        self.user = User.objects.get(email="ops@assetcorp.io")
        self.employee = Employee.objects.filter(company=self.company).first()
        self.category = AssetCategory.objects.create(company=self.company, name="Laptop")
        self.client.force_authenticate(user=self.user)

    def test_asset_lifecycle_and_double_assign_rejected(self):
        create_resp = self.client.post(
            "/api/inventory/assets/create/",
            {
                "category": self.category.id,
                "asset_tag": "LAP-001",
                "name": "MacBook Pro 14",
                "purchase_date": str(date(2026, 1, 15)),
            },
            format="json",
        )
        self.assertEqual(create_resp.status_code, 201, create_resp.content)
        asset_id = create_resp.json()["id"]

        assign_resp = self.client.post(
            f"/api/inventory/assets/{asset_id}/assign/",
            {"employee": self.employee.id, "remarks": "Onboarding"},
            format="json",
        )
        self.assertEqual(assign_resp.status_code, 201, assign_resp.content)

        # Cannot assign an already-assigned asset
        double_assign = self.client.post(
            f"/api/inventory/assets/{asset_id}/assign/",
            {"employee": self.employee.id},
            format="json",
        )
        self.assertEqual(double_assign.status_code, 400)

        # Return asset then retire it
        ret_resp = self.client.post(
            f"/api/inventory/assets/{asset_id}/return/",
            {"remarks": "Returned cleanly"},
            format="json",
        )
        self.assertEqual(ret_resp.status_code, 200, ret_resp.content)

        retire_resp = self.client.post(
            f"/api/inventory/assets/{asset_id}/retire/",
            {"reason": "End of lifecycle"},
            format="json",
        )
        self.assertEqual(retire_resp.status_code, 200, retire_resp.content)
        self.assertEqual(retire_resp.json()["status"], AssetStatus.RETIRED)

    def test_inventory_company_isolation_and_founder_rbac(self):
        from accounts.models import Role

        # Create a custom role in Company A initially WITHOUT inventory permissions
        inv_role = Role.objects.create(
            company=self.company,
            role_name="Operations Clerk",
            role_code="OPS_CLERK",
        )
        clerk_user = User.objects.create_user(
            email="clerk@assetcorp.io",
            username="ops_clerk",
            password="Password123!",
            company=self.company,
            role=inv_role,
        )

        # Seed Company A asset (unassigned) + assign a second asset to clerk's colleague
        asset_a = self.client.post(
            "/api/inventory/assets/create/",
            {"category": self.category.id, "asset_tag": "CORP-A-1", "name": "Secret A Laptop"},
            format="json",
        ).json()

        # Clerk WITHOUT inventory permissions is blocked from categories, vendors, maintenance, create, assign, and cannot view unassigned Company A asset detail
        self.client.force_authenticate(user=clerk_user)
        self.assertEqual(self.client.get("/api/inventory/categories/").status_code, 403)
        self.assertEqual(self.client.get("/api/inventory/vendors/").status_code, 403)
        self.assertEqual(self.client.get("/api/inventory/maintenance/").status_code, 403)
        self.assertEqual(self.client.get(f"/api/inventory/assets/{asset_a['id']}/").status_code, 404)
        self.assertEqual(
            self.client.post("/api/inventory/categories/", {"name": "Blocked Cat"}, format="json").status_code,
            403,
        )
        self.assertEqual(
            self.client.post(
                "/api/inventory/assets/create/",
                {"category": self.category.id, "asset_tag": "BLK-1", "name": "Blocked Item"},
                format="json",
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(
                f"/api/inventory/assets/{asset_a['id']}/assign/",
                {"employee": self.employee.id},
                format="json",
            ).status_code,
            403,
        )

        # Founder/Admin grants inventory.view + inventory.create + inventory.update to Operations Clerk via Settings Role API
        self.client.force_authenticate(user=self.user)
        grant_resp = self.client.patch(
            f"/api/auth/roles/{inv_role.id}/",
            {"permission_codes": ["inventory.view", "inventory.create", "inventory.update"]},
            format="json",
        )
        self.assertEqual(grant_resp.status_code, 200, grant_resp.content)

        # Now Clerk CAN view, create categories/vendors/assets, and assign/return within Company A
        self.client.force_authenticate(user=clerk_user)
        self.assertEqual(self.client.get("/api/inventory/categories/").status_code, 200)
        new_cat = self.client.post("/api/inventory/categories/", {"name": "Monitors"}, format="json")
        self.assertEqual(new_cat.status_code, 201, new_cat.content)
        new_ven = self.client.post("/api/inventory/vendors/", {"name": "BenQ Direct"}, format="json")
        self.assertEqual(new_ven.status_code, 201, new_ven.content)
        new_asset = self.client.post(
            "/api/inventory/assets/create/",
            {
                "category": new_cat.json()["id"],
                "vendor": new_ven.json()["id"],
                "asset_tag": "CLK-MON-1",
                "name": "BenQ 27 4K",
            },
            format="json",
        )
        self.assertEqual(new_asset.status_code, 201, new_asset.content)
        self.assertEqual(
            self.client.post(
                f"/api/inventory/assets/{new_asset.json()['id']}/assign/",
                {"employee": self.employee.id},
                format="json",
            ).status_code,
            201,
        )

        # Founder/Admin revokes inventory.create & inventory.update -> blocked again immediately
        self.client.force_authenticate(user=self.user)
        self.assertEqual(
            self.client.patch(
                f"/api/auth/roles/{inv_role.id}/",
                {"permission_codes": ["inventory.view"]},
                format="json",
            ).status_code,
            200,
        )
        self.client.force_authenticate(user=clerk_user)
        self.assertEqual(self.client.get("/api/inventory/assets/").status_code, 200)
        self.assertEqual(
            self.client.post(
                "/api/inventory/assets/create/",
                {"category": self.category.id, "asset_tag": "REVOKED-1", "name": "Denied"},
                format="json",
            ).status_code,
            403,
        )

        # Company B is strictly isolated from Company A's categories, vendors, assets, and assignments
        self.client.post(
            "/api/auth/register/",
            {
                "company_name": "Rival Goods Inc",
                "email": "boss@rival.io",
                "username": "rival_boss",
                "password": "Password123!",
                "confirm_password": "Password123!",
            },
            format="json",
        )
        rival_user = User.objects.get(email="boss@rival.io")
        self.client.force_authenticate(user=rival_user)
        self.assertEqual(self.client.get(f"/api/inventory/assets/{asset_a['id']}/").status_code, 404)
        self.assertNotIn("Secret A Laptop", self.client.get("/api/inventory/assets/").content.decode())
        self.assertNotIn("BenQ Direct", self.client.get("/api/inventory/vendors/").content.decode())
        self.assertEqual(
            self.client.post(
                "/api/inventory/assets/create/",
                {"category": self.category.id, "asset_tag": "RIV-1", "name": "Cross Category"},
                format="json",
            ).status_code,
            400,
        )
        self.assertEqual(
            self.client.post(
                f"/api/inventory/assets/{asset_a['id']}/assign/",
                {"employee": self.employee.id},
                format="json",
            ).status_code,
            404,
        )
