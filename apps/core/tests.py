from datetime import date
from io import StringIO

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from apps.assets.models import Asset
from apps.assignments.models import Assignment
from apps.inventory.models import InventoryItem, StockTransaction
from apps.maintenance.models import RepairTicket

User = get_user_model()


def make_asset(tag="AST-T1", **kwargs):
    defaults = dict(
        asset_tag=tag,
        name="Test Laptop",
        asset_type=Asset.AssetType.LAPTOP,
        serial_number=f"SN-{tag}",
        purchase_date=date(2025, 1, 1),
    )
    defaults.update(kwargs)
    return Asset.objects.create(**defaults)


class UserRoleTests(TestCase):
    def test_admin_role_gets_staff_access(self):
        user = User.objects.create_user("boss", password="x", role=User.Role.ADMIN)
        self.assertTrue(user.is_staff)
        self.assertTrue(user.is_admin)

    def test_superuser_is_admin(self):
        user = User.objects.create_superuser("root", password="x")
        self.assertEqual(user.role, User.Role.ADMIN)

    def test_employee_is_not_staff(self):
        user = User.objects.create_user("emp", password="x")
        self.assertEqual(user.role, User.Role.EMPLOYEE)
        self.assertFalse(user.is_staff)


class AssetStatusSyncTests(TestCase):
    def setUp(self):
        self.emp = User.objects.create_user("emp", password="x")
        self.asset = make_asset()

    def test_assign_and_return_updates_status(self):
        a = Assignment.objects.create(asset=self.asset, employee=self.emp)
        self.asset.refresh_from_db()
        self.assertEqual(self.asset.status, Asset.Status.ASSIGNED)

        a.mark_returned()
        self.asset.refresh_from_db()
        self.assertEqual(self.asset.status, Asset.Status.AVAILABLE)

    def test_repair_ticket_overrides_then_restores_status(self):
        Assignment.objects.create(asset=self.asset, employee=self.emp)
        ticket = RepairTicket.objects.create(asset=self.asset, issue="Broken screen")
        self.asset.refresh_from_db()
        self.assertEqual(self.asset.status, Asset.Status.UNDER_REPAIR)

        ticket.status = RepairTicket.Status.RESOLVED
        ticket.save()
        self.assertIsNotNone(ticket.resolved_at)
        self.asset.refresh_from_db()
        self.assertEqual(self.asset.status, Asset.Status.ASSIGNED)

    def test_deleting_assignment_frees_asset(self):
        a = Assignment.objects.create(asset=self.asset, employee=self.emp)
        a.delete()
        self.asset.refresh_from_db()
        self.assertEqual(self.asset.status, Asset.Status.AVAILABLE)

    def test_retired_status_is_not_overwritten(self):
        self.asset.status = Asset.Status.RETIRED
        self.asset.save()
        RepairTicket.objects.create(asset=self.asset, issue="x", status=RepairTicket.Status.CLOSED)
        self.asset.refresh_from_db()
        self.assertEqual(self.asset.status, Asset.Status.RETIRED)


class AssignmentValidationTests(TestCase):
    def setUp(self):
        self.emp1 = User.objects.create_user("e1", password="x")
        self.emp2 = User.objects.create_user("e2", password="x")
        self.asset = make_asset()

    def test_cannot_double_assign(self):
        Assignment.objects.create(asset=self.asset, employee=self.emp1)
        dup = Assignment(asset=self.asset, employee=self.emp2)
        with self.assertRaises(ValidationError):
            dup.full_clean()
        with self.assertRaises(IntegrityError), transaction.atomic():
            dup.save()

    def test_cannot_assign_asset_under_repair(self):
        RepairTicket.objects.create(asset=self.asset, issue="x")
        self.asset.refresh_from_db()
        with self.assertRaises(ValidationError):
            Assignment(asset=self.asset, employee=self.emp1).full_clean()

    def test_existing_holder_can_edit_while_under_repair(self):
        a = Assignment.objects.create(asset=self.asset, employee=self.emp1)
        RepairTicket.objects.create(asset=self.asset, issue="x")
        a.refresh_from_db()
        a.notes = "updated"
        a.full_clean()  # must not raise

    def test_return_before_assign_rejected(self):
        a = Assignment(asset=self.asset, employee=self.emp1, date_assigned=date(2025, 5, 1), date_returned=date(2025, 4, 1))
        with self.assertRaises(ValidationError):
            a.full_clean()


class InventoryTests(TestCase):
    def setUp(self):
        self.item = InventoryItem.objects.create(sku="X1", name="Cable", item_type="CABLE", quantity=10, threshold=3)

    def test_stock_in_and_out(self):
        StockTransaction.objects.create(item=self.item, transaction_type="OUT", quantity=8)
        self.item.refresh_from_db()
        self.assertEqual(self.item.quantity, 2)
        self.assertTrue(self.item.is_low_stock)
        self.assertIn(self.item, InventoryItem.objects.low_stock())

        StockTransaction.objects.create(item=self.item, transaction_type="IN", quantity=5)
        self.item.refresh_from_db()
        self.assertEqual(self.item.quantity, 7)

    def test_cannot_issue_more_than_stock(self):
        tx = StockTransaction(item=self.item, transaction_type="OUT", quantity=11)
        with self.assertRaises(ValidationError):
            tx.full_clean()
        with self.assertRaises(ValidationError):
            tx.save()
        self.item.refresh_from_db()
        self.assertEqual(self.item.quantity, 10)


class ViewTests(TestCase):
    def setUp(self):
        self.emp = User.objects.create_user("emp", password="pw")
        self.asset = make_asset()
        Assignment.objects.create(asset=self.asset, employee=self.emp)

    def test_dashboard_requires_login(self):
        resp = self.client.get(reverse("core:dashboard"))
        self.assertEqual(resp.status_code, 302)

    def test_employee_raises_ticket_for_own_asset(self):
        self.client.login(username="emp", password="pw")
        resp = self.client.post(
            reverse("core:raise_ticket"), {"asset": self.asset.pk, "issue": "Dead pixel", "priority": "LOW"}
        )
        self.assertRedirects(resp, reverse("core:dashboard"))
        ticket = RepairTicket.objects.get()
        self.assertEqual(ticket.reported_by, self.emp)

    def test_employee_cannot_ticket_someone_elses_asset(self):
        other = make_asset("AST-T2")
        self.client.login(username="emp", password="pw")
        resp = self.client.post(reverse("core:raise_ticket"), {"asset": other.pk, "issue": "x", "priority": "LOW"})
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(RepairTicket.objects.exists())


class SeedAndAdminSmokeTests(TestCase):
    def test_seed_and_admin_pages_render(self):
        call_command("seed_data", verbosity=0, stdout=StringIO())
        self.assertGreater(Asset.objects.count(), 0)
        self.client.force_login(User.objects.get(username="admin"))
        for name in (
            "admin:assets_asset_changelist",
            "admin:inventory_inventoryitem_changelist",
            "admin:assignments_assignment_changelist",
            "admin:maintenance_repairticket_changelist",
            "admin:inventory_stocktransaction_changelist",
            "admin:accounts_user_changelist",
            "admin:assets_asset_add",
            "core:dashboard",
        ):
            with self.subTest(page=name):
                self.assertEqual(self.client.get(reverse(name)).status_code, 200)
        asset = Asset.objects.first()
        self.assertEqual(self.client.get(reverse("admin:assets_asset_change", args=[asset.pk])).status_code, 200)


class ChartDataTests(TestCase):
    def test_bar_rows_scale_to_largest_value(self):
        from apps.core.charts import bar_rows

        chart = bar_rows([("A", 10), ("B", 5), ("C", 0)])
        self.assertEqual(chart["total"], 15)
        self.assertEqual([r["length"] for r in chart["rows"]], [100, 50, 0])
        self.assertEqual([r["share"] for r in chart["rows"]], [67, 33, 0])

    def test_bar_rows_empty(self):
        from apps.core.charts import bar_rows

        self.assertEqual(bar_rows([]), {"total": 0, "rows": []})

    def test_dashboard_charts_render_for_each_role(self):
        call_command("seed_data", verbosity=0, stdout=StringIO())
        expectations = {
            "admin": ["Assets by status", "Assets by type", "Repair tickets by status", "Assets purchased per year"],
            "tech.ravi": ["My open tickets by priority"],
        }
        for username, titles in expectations.items():
            self.client.force_login(User.objects.get(username=username))
            html = self.client.get(reverse("core:dashboard")).content.decode()
            for title in titles:
                with self.subTest(user=username, chart=title):
                    self.assertIn(title, html)
            self.assertIn("--len:", html)
