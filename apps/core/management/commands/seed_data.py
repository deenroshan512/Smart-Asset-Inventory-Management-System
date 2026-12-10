"""
Populate the database with realistic dummy data.

    python manage.py seed_data            # add data (idempotent for users/inventory)
    python manage.py seed_data --flush    # wipe business data first
"""

import random
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from apps.assets.models import Asset
from apps.assignments.models import Assignment
from apps.inventory.models import InventoryItem, StockTransaction
from apps.maintenance.models import RepairTicket

User = get_user_model()

# Demo passwords, one per role (change them before any real deployment).
ROLE_PASSWORDS = {
    User.Role.ADMIN: "Admin@2026",
    User.Role.TECHNICIAN: "Tech@2026",
    User.Role.EMPLOYEE: "Employee@2026",
}

USERS = [
    # username, first, last, role, department
    ("admin", "Asha", "Menon", User.Role.ADMIN, "IT"),
    ("tech.ravi", "Ravi", "Kumar", User.Role.TECHNICIAN, "IT Support"),
    ("tech.meera", "Meera", "Iyer", User.Role.TECHNICIAN, "IT Support"),
    ("john.doe", "John", "Doe", User.Role.EMPLOYEE, "Engineering"),
    ("priya.s", "Priya", "Sharma", User.Role.EMPLOYEE, "Engineering"),
    ("arjun.n", "Arjun", "Nair", User.Role.EMPLOYEE, "Design"),
    ("fatima.k", "Fatima", "Khan", User.Role.EMPLOYEE, "Finance"),
    ("li.wei", "Li", "Wei", User.Role.EMPLOYEE, "Sales"),
    ("sara.j", "Sara", "Joseph", User.Role.EMPLOYEE, "HR"),
    ("vikram.r", "Vikram", "Rao", User.Role.EMPLOYEE, "Operations"),
]

ASSET_CATALOG = [
    # type, name, brand, model, unit cost
    (Asset.AssetType.LAPTOP, "Dell Latitude 7440", "Dell", "LAT-7440", 98000),
    (Asset.AssetType.LAPTOP, "MacBook Pro 14", "Apple", "MBP14-M3", 185000),
    (Asset.AssetType.LAPTOP, "ThinkPad T14", "Lenovo", "T14-G4", 89000),
    (Asset.AssetType.DESKTOP, "OptiPlex 7010", "Dell", "OPT-7010", 62000),
    (Asset.AssetType.MONITOR, "UltraSharp 27\"", "Dell", "U2723QE", 42000),
    (Asset.AssetType.MONITOR, "LG 24\" IPS", "LG", "24MP400", 11000),
    (Asset.AssetType.MOBILE, "iPhone 15", "Apple", "A3090", 79000),
    (Asset.AssetType.MOBILE, "Galaxy Tab S9", "Samsung", "SM-X710", 72000),
    (Asset.AssetType.PERIPHERAL, "MX Keys Combo", "Logitech", "MX-KEYS", 12000),
    (Asset.AssetType.NETWORK, "Wi-Fi 6 Access Point", "Ubiquiti", "U6-PRO", 18000),
    (Asset.AssetType.FURNITURE, "Ergonomic Chair", "Featherlite", "LIBERATE", 24000),
    (Asset.AssetType.FURNITURE, "Standing Desk", "Flexispot", "E7", 38000),
    (Asset.AssetType.TOOL, "Cordless Drill", "Bosch", "GSR-120", 7500),
    (Asset.AssetType.TOOL, "Network Cable Tester", "Fluke", "MS2-100", 21000),
]

LOCATIONS = ["HQ - Floor 1", "HQ - Floor 2", "HQ - Floor 3", "Server Room", "Warehouse", "Branch - Kochi"]

INVENTORY = [
    # sku, name, type, qty, threshold, unit, cost
    ("CBL-HDMI-2M", "HDMI Cable 2m", InventoryItem.ItemType.CABLE, 40, 10, "pcs", 350),
    ("CBL-USBC-1M", "USB-C to USB-C Cable 1m", InventoryItem.ItemType.CABLE, 6, 10, "pcs", 450),
    ("CBL-CAT6-3M", "Cat6 Ethernet Cable 3m", InventoryItem.ItemType.CABLE, 55, 15, "pcs", 220),
    ("ADP-USBC-HUB", "USB-C Multiport Adapter", InventoryItem.ItemType.CABLE, 3, 5, "pcs", 2800),
    ("PRN-TONER-HP", "HP 76A Toner Cartridge", InventoryItem.ItemType.PRINTER, 4, 4, "pcs", 6500),
    ("PRN-PAPER-A4", "A4 Paper Ream (500)", InventoryItem.ItemType.STATIONERY, 120, 30, "reams", 290),
    ("PRN-LJ-M404", "HP LaserJet Pro M404dn", InventoryItem.ItemType.PRINTER, 2, 1, "pcs", 24000),
    ("ACC-MOUSE-WL", "Wireless Mouse", InventoryItem.ItemType.ACCESSORY, 18, 8, "pcs", 900),
    ("ACC-HEADSET", "USB Headset", InventoryItem.ItemType.ACCESSORY, 0, 5, "pcs", 2200),
    ("ACC-WEBCAM", "1080p Webcam", InventoryItem.ItemType.ACCESSORY, 9, 4, "pcs", 3200),
    ("SPR-SSD-1TB", "NVMe SSD 1TB", InventoryItem.ItemType.SPARE_PART, 7, 3, "pcs", 6800),
    ("SPR-RAM-16G", "DDR5 RAM 16GB", InventoryItem.ItemType.SPARE_PART, 2, 4, "pcs", 4200),
    ("CON-WIPES", "Screen Cleaning Wipes", InventoryItem.ItemType.CONSUMABLE, 60, 20, "packs", 150),
    ("CON-BATT-AA", "AA Batteries (4-pack)", InventoryItem.ItemType.CONSUMABLE, 12, 15, "packs", 180),
    ("STN-NOTEBOOK", "Spiral Notebook", InventoryItem.ItemType.STATIONERY, 85, 25, "pcs", 60),
]

ISSUES = [
    ("Battery drains very quickly", RepairTicket.Priority.MEDIUM),
    ("Screen flickering", RepairTicket.Priority.HIGH),
    ("Keyboard keys not responding", RepairTicket.Priority.MEDIUM),
    ("Device won't power on", RepairTicket.Priority.CRITICAL),
    ("Wobbly / broken armrest", RepairTicket.Priority.LOW),
    ("Overheating under load", RepairTicket.Priority.HIGH),
    ("Wi-Fi keeps disconnecting", RepairTicket.Priority.MEDIUM),
    ("Cracked screen", RepairTicket.Priority.HIGH),
]


class Command(BaseCommand):
    help = "Seed the database with dummy users, assets, inventory, assignments and repair tickets."

    def add_arguments(self, parser):
        parser.add_argument("--flush", action="store_true", help="Delete existing business data first.")
        parser.add_argument("--assets", type=int, default=40, help="Number of assets to create (default 40).")
        parser.add_argument("--seed", type=int, default=42, help="Random seed for reproducible data.")
        parser.add_argument(
            "--reset-passwords", action="store_true", help="Reset existing seeded users to their role password."
        )

    @transaction.atomic
    def handle(self, *args, **opts):
        rng = random.Random(opts["seed"])
        today = timezone.localdate()

        if opts["flush"]:
            self.stdout.write("Flushing existing data...")
            StockTransaction.objects.all().delete()
            RepairTicket.objects.all().delete()
            Assignment.objects.all().delete()
            Asset.objects.all().delete()
            InventoryItem.objects.all().delete()

        users = self._create_users(reset_passwords=opts["reset_passwords"])
        admin = users["admin"]
        technicians = [u for u in users.values() if u.role == User.Role.TECHNICIAN]
        employees = [u for u in users.values() if u.role == User.Role.EMPLOYEE]

        # --- Assets ------------------------------------------------------
        start = Asset.objects.count() + 1
        assets = []
        for i in range(start, start + opts["assets"]):
            a_type, name, brand, model, cost = rng.choice(ASSET_CATALOG)
            purchase_date = today - timedelta(days=rng.randint(30, 1400))
            assets.append(
                Asset.objects.create(
                    asset_tag=f"AST-{i:04d}",
                    name=name,
                    asset_type=a_type,
                    brand=brand,
                    model_number=model,
                    serial_number=f"{brand[:3].upper()}-{rng.randint(10**7, 10**8 - 1)}-{i}",
                    purchase_date=purchase_date,
                    purchase_cost=Decimal(cost),
                    warranty_expiry=purchase_date + timedelta(days=rng.choice([365, 730, 1095])),
                    location=rng.choice(LOCATIONS),
                )
            )
        # A couple of assets taken out of service
        for asset in assets[-2:]:
            asset.status = Asset.Status.RETIRED
            asset.save(update_fields=["status"])
        usable = assets[:-2]

        # --- Assignments (history + current) ----------------------------
        rng.shuffle(usable)
        for asset in usable[:8]:  # returned in the past
            assigned = asset.purchase_date + timedelta(days=rng.randint(1, 20))
            Assignment.objects.create(
                asset=asset,
                employee=rng.choice(employees),
                assigned_by=admin,
                date_assigned=assigned,
                date_returned=min(today, assigned + timedelta(days=rng.randint(30, 200))),
                condition_on_return=rng.choice([Assignment.Condition.GOOD, Assignment.Condition.FAIR]),
            )
        currently_assigned = usable[: int(len(usable) * 0.6)]
        for asset in currently_assigned:
            Assignment.objects.create(
                asset=asset,
                employee=rng.choice(employees),
                assigned_by=admin,
                date_assigned=today - timedelta(days=rng.randint(1, 25)),
                expected_return_date=rng.choice([None, today + timedelta(days=rng.randint(-10, 180))]),
                condition_on_assign=rng.choice([Assignment.Condition.NEW, Assignment.Condition.GOOD]),
            )

        # --- Repair tickets --------------------------------------------
        statuses = [s for s, _ in RepairTicket.Status.choices]
        for asset in rng.sample(usable, k=min(12, len(usable))):
            issue, priority = rng.choice(ISSUES)
            holder = asset.current_assignment
            RepairTicket.objects.create(
                asset=asset,
                issue=issue,
                description=f"Reported issue on {asset.name}: {issue.lower()}.",
                priority=priority,
                status=rng.choice(statuses),
                reported_by=holder.employee if holder else admin,
                assigned_technician=rng.choice(technicians + [None]),
            )

        # --- Inventory -------------------------------------------------
        for sku, name, i_type, qty, threshold, unit, cost in INVENTORY:
            item, created = InventoryItem.objects.get_or_create(
                sku=sku,
                defaults=dict(
                    name=name,
                    item_type=i_type,
                    quantity=0,
                    threshold=threshold,
                    unit=unit,
                    unit_cost=Decimal(cost),
                    location=rng.choice(["Store Room A", "Store Room B", "IT Cage"]),
                    supplier=rng.choice(["TechSupply Co.", "OfficeMart", "NetParts Ltd."]),
                ),
            )
            if created and qty:
                StockTransaction.objects.create(
                    item=item, transaction_type="IN", quantity=qty + 5, performed_by=admin, note="Opening stock"
                )
                StockTransaction.objects.create(
                    item=item,
                    transaction_type="OUT",
                    quantity=5,
                    issued_to=rng.choice(employees),
                    performed_by=admin,
                    note="Issued to employee",
                )

        self.stdout.write(self.style.SUCCESS(self._summary()))
        self.stdout.write("Login passwords by role:")
        for role, password in ROLE_PASSWORDS.items():
            self.stdout.write(f"  {role.label:<11} {password}")

    def _create_users(self, reset_passwords=False):
        users = {}
        for idx, (username, first, last, role, dept) in enumerate(USERS, start=1):
            user, created = User.objects.get_or_create(
                username=username,
                defaults=dict(
                    first_name=first,
                    last_name=last,
                    email=f"{username}@example.com",
                    role=role,
                    department=dept,
                    employee_id=f"EMP{idx:03d}",
                    is_superuser=(role == User.Role.ADMIN),
                ),
            )
            if created or reset_passwords:
                user.set_password(ROLE_PASSWORDS[user.role])
                user.save()
            users[username] = user
        return users

    def _summary(self):
        return (
            f"Seed complete: {User.objects.count()} users, {Asset.objects.count()} assets, "
            f"{Assignment.objects.active().count()} active assignments, "
            f"{RepairTicket.objects.active().count()} open tickets, "
            f"{InventoryItem.objects.count()} inventory items "
            f"({InventoryItem.objects.low_stock().count()} low stock)."
        )
