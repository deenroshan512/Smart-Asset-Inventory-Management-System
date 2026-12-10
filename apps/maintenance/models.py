from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q
from django.utils import timezone

from apps.assets.models import Asset
from apps.core.models import TimeStampedModel


class RepairTicketQuerySet(models.QuerySet):
    def active(self):
        return self.filter(status__in=RepairTicket.ACTIVE_STATUSES)


class RepairTicket(TimeStampedModel):
    """A repair / maintenance request raised against an asset."""

    class Status(models.TextChoices):
        OPEN = "OPEN", "Open"
        IN_PROGRESS = "IN_PROGRESS", "In Progress"
        ON_HOLD = "ON_HOLD", "On Hold"
        RESOLVED = "RESOLVED", "Resolved"
        CLOSED = "CLOSED", "Closed"

    class Priority(models.TextChoices):
        LOW = "LOW", "Low"
        MEDIUM = "MEDIUM", "Medium"
        HIGH = "HIGH", "High"
        CRITICAL = "CRITICAL", "Critical"

    # While a ticket is in one of these states the asset is "Under Repair".
    ACTIVE_STATUSES = (Status.OPEN, Status.IN_PROGRESS, Status.ON_HOLD)
    DONE_STATUSES = (Status.RESOLVED, Status.CLOSED)

    asset = models.ForeignKey(Asset, on_delete=models.PROTECT, related_name="repair_tickets")
    issue = models.CharField(max_length=200, help_text="Short summary of the problem.")
    description = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.OPEN, db_index=True)
    priority = models.CharField(max_length=10, choices=Priority.choices, default=Priority.MEDIUM, db_index=True)
    reported_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reported_tickets",
    )
    assigned_technician = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="technician_tickets",
        limit_choices_to=Q(role__in=["TECHNICIAN", "ADMIN"], is_active=True),
    )
    resolution_notes = models.TextField(blank=True)
    repair_cost = models.DecimalField(
        max_digits=10, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(0)]
    )
    resolved_at = models.DateTimeField(null=True, blank=True, editable=False)

    objects = RepairTicketQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.ticket_number} - {self.issue}"

    @property
    def ticket_number(self):
        return f"TKT-{self.pk:05d}" if self.pk else "TKT-NEW"

    @property
    def is_active(self):
        return self.status in self.ACTIVE_STATUSES

    def save(self, *args, **kwargs):
        # Stamp / clear the resolution time automatically.
        if self.status in self.DONE_STATUSES and self.resolved_at is None:
            self.resolved_at = timezone.now()
        elif self.status in self.ACTIVE_STATUSES:
            self.resolved_at = None
        update_fields = kwargs.get("update_fields")
        if update_fields is not None and "status" in update_fields:
            kwargs["update_fields"] = set(update_fields) | {"resolved_at"}
        super().save(*args, **kwargs)
