from django.core.validators import MinValueValidator
from django.db import models
from django.urls import reverse

from apps.core.models import TimeStampedModel


class Asset(TimeStampedModel):
    """A trackable, serialised company asset (laptop, monitor, chair, drill...)."""

    class AssetType(models.TextChoices):
        LAPTOP = "LAPTOP", "Laptop"
        DESKTOP = "DESKTOP", "Desktop"
        MONITOR = "MONITOR", "Monitor"
        MOBILE = "MOBILE", "Mobile / Tablet"
        PERIPHERAL = "PERIPHERAL", "Peripheral"
        NETWORK = "NETWORK", "Network Device"
        FURNITURE = "FURNITURE", "Furniture"
        TOOL = "TOOL", "Tool"
        OTHER = "OTHER", "Other"

    class Status(models.TextChoices):
        AVAILABLE = "AVAILABLE", "Available"
        ASSIGNED = "ASSIGNED", "Assigned"
        UNDER_REPAIR = "UNDER_REPAIR", "Under Repair"
        RETIRED = "RETIRED", "Retired"
        LOST = "LOST", "Lost"

    # Statuses set by a human that must never be overwritten by automatic sync.
    MANUAL_STATUSES = {Status.RETIRED, Status.LOST}

    asset_tag = models.CharField(
        max_length=30, unique=True, help_text="Internal tag printed on the asset label, e.g. AST-0001."
    )
    name = models.CharField(max_length=150)
    asset_type = models.CharField("type", max_length=20, choices=AssetType.choices, db_index=True)
    brand = models.CharField(max_length=100, blank=True)
    model_number = models.CharField(max_length=100, blank=True)
    serial_number = models.CharField(max_length=100, unique=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.AVAILABLE, db_index=True)
    purchase_date = models.DateField()
    purchase_cost = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(0)]
    )
    warranty_expiry = models.DateField(null=True, blank=True)
    location = models.CharField(max_length=150, blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["asset_tag"]
        indexes = [models.Index(fields=["status", "asset_type"])]

    def __str__(self):
        return f"{self.asset_tag} - {self.name}"

    def get_absolute_url(self):
        return reverse("admin:assets_asset_change", args=[self.pk])

    # ------------------------------------------------------------------ #
    # Business logic
    # ------------------------------------------------------------------ #
    @property
    def current_assignment(self):
        return self.assignments.filter(date_returned__isnull=True).select_related("employee").first()

    @property
    def is_assignable(self):
        return self.status == self.Status.AVAILABLE

    def compute_status(self):
        """Derive the status from open repair tickets and active assignments."""
        from apps.maintenance.models import RepairTicket

        if self.status in self.MANUAL_STATUSES:
            return self.status
        if self.repair_tickets.filter(status__in=RepairTicket.ACTIVE_STATUSES).exists():
            return self.Status.UNDER_REPAIR
        if self.assignments.filter(date_returned__isnull=True).exists():
            return self.Status.ASSIGNED
        return self.Status.AVAILABLE

    def refresh_status(self):
        """Recalculate and persist the status if it changed. Returns the status."""
        new_status = self.compute_status()
        if new_status != self.status:
            self.status = new_status
            self.save(update_fields=["status", "updated_at"])
        return self.status
