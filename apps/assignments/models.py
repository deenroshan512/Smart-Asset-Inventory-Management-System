from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import F, Q
from django.utils import timezone

from apps.assets.models import Asset
from apps.core.models import TimeStampedModel


class AssignmentQuerySet(models.QuerySet):
    def active(self):
        return self.filter(date_returned__isnull=True)

    def returned(self):
        return self.filter(date_returned__isnull=False)


class Assignment(TimeStampedModel):
    """Records an asset being handed to an employee and (later) returned."""

    class Condition(models.TextChoices):
        NEW = "NEW", "New"
        GOOD = "GOOD", "Good"
        FAIR = "FAIR", "Fair"
        DAMAGED = "DAMAGED", "Damaged"

    asset = models.ForeignKey(Asset, on_delete=models.PROTECT, related_name="assignments")
    employee = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="assignments")
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assignments_made",
    )
    date_assigned = models.DateField(default=timezone.localdate)
    expected_return_date = models.DateField(null=True, blank=True)
    date_returned = models.DateField(null=True, blank=True)
    condition_on_assign = models.CharField(max_length=10, choices=Condition.choices, default=Condition.GOOD)
    condition_on_return = models.CharField(max_length=10, choices=Condition.choices, blank=True)
    notes = models.TextField(blank=True)

    objects = AssignmentQuerySet.as_manager()

    class Meta:
        ordering = ["-date_assigned", "-id"]
        constraints = [
            # An asset can only be held by one person at a time.
            models.UniqueConstraint(
                fields=["asset"],
                condition=Q(date_returned__isnull=True),
                name="unique_active_assignment_per_asset",
                violation_error_message="This asset is already assigned and has not been returned.",
            ),
            models.CheckConstraint(
                condition=Q(date_returned__isnull=True) | Q(date_returned__gte=F("date_assigned")),
                name="assignment_return_after_assign",
                violation_error_message="Return date cannot be before the assignment date.",
            ),
        ]

    def __str__(self):
        return f"{self.asset.asset_tag} -> {self.employee}"

    @property
    def is_active(self):
        return self.date_returned is None

    @property
    def is_overdue(self):
        return (
            self.is_active
            and self.expected_return_date is not None
            and self.expected_return_date < timezone.localdate()
        )

    def clean(self):
        super().clean()
        if not self.asset_id:
            return

        if self.date_returned and self.date_assigned and self.date_returned < self.date_assigned:
            raise ValidationError({"date_returned": "Return date cannot be before the assignment date."})

        if self.is_active:
            # Only validate availability when creating, or when (re)opening an assignment.
            others = Assignment.objects.active().filter(asset_id=self.asset_id).exclude(pk=self.pk)
            if others.exists():
                raise ValidationError({"asset": f"{self.asset} is already assigned to {others.first().employee}."})
            # Status check applies only when the asset is newly being handed out
            # (an existing holder keeps it even if it later goes under repair).
            previous = (
                None
                if self._state.adding
                else Assignment.objects.filter(pk=self.pk).values("asset_id", "date_returned").first()
            )
            newly_handed_out = (
                previous is None
                or previous["asset_id"] != self.asset_id
                or previous["date_returned"] is not None
            )
            if newly_handed_out and self.asset.status in (
                Asset.Status.RETIRED,
                Asset.Status.LOST,
                Asset.Status.UNDER_REPAIR,
            ):
                raise ValidationError(
                    {"asset": f"{self.asset} cannot be assigned while its status is '{self.asset.get_status_display()}'."}
                )

    def mark_returned(self, condition="", date=None, notes=""):
        if not self.is_active:
            return
        self.date_returned = date or timezone.localdate()
        if condition:
            self.condition_on_return = condition
        if notes:
            self.notes = f"{self.notes}\n{notes}".strip()
        self.save()
