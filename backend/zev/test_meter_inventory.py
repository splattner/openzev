"""The inventory bulk action uses one scoped status PATCH per changed point."""

from django.test import TestCase
from django.utils import timezone

from zev.test_access_scoping import GrantWorldMixin


class MeterInventoryTests(GrantWorldMixin, TestCase):
    def patch_status(self, role, zev, active):
        return self.client_as(role).patch(
            f"/api/v1/zev/metering-points/{self.tenant_meter.pk}/?zev_id={zev.pk}",
            {"is_active": active},
            format="json",
        )

    def test_read_access_and_management_elsewhere_do_not_allow_status_changes(self):
        for role, status in (("viewer", 403), ("tenant", 403), ("viewer_manager", 404)):
            with self.subTest(role=role):
                response = self.patch_status(role, self.alpha, False)
                self.assertEqual(response.status_code, status, response.content)
        self.tenant_meter.refresh_from_db()
        self.assertTrue(self.tenant_meter.is_active)

    def test_even_an_admin_cannot_patch_a_meter_outside_the_selected_zev(self):
        response = self.patch_status("admin", self.beta, False)
        self.assertEqual(response.status_code, 404, response.content)
        self.tenant_meter.refresh_from_db()
        self.assertTrue(self.tenant_meter.is_active)

    def test_manager_deactivation_and_admin_reactivation_preserve_assignments(self):
        assignments = list(self.tenant_meter.assignments.values())
        self.assertTrue(assignments)
        response = self.patch_status("owner", self.alpha, False)
        self.assertEqual(response.status_code, 200, response.content)
        self.assertFalse(response.json()["is_active"])
        self.alpha.disabled_at = timezone.now()
        self.alpha.save()
        self.assertEqual(self.patch_status("owner", self.alpha, True).status_code, 403)
        response = self.patch_status("admin", self.alpha, True)
        self.assertEqual(response.status_code, 200, response.content)
        self.assertTrue(response.json()["is_active"])
        self.assertEqual(list(self.tenant_meter.assignments.values()), assignments)
