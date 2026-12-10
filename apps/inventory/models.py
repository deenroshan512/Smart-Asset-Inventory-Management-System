from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models, transaction
from django.db.models import F

from apps.core.models import TimeStampedModel


class InventoryItemQuerySet(models.QuerySet):
    def low_stock(self):
        return self.filter(quantity__lte=F("threshold"))

    def in_stock(self):
        return self.filter(quantity__gt=F("threshold"))


class InventoryItem(TimeStampedModel):
    """Bulk / consumable stock tracked by quantity (cables, toner, paper...)."""

    class ItemType(models.TextChoices):
        CONSUMABLE = "CONSUMABLE", "Consumable"
        CABLE = "CABLE", "Cable / Adapter"
        PRINTER = "PRINTER", "Printer & Supplies"
        ACCESSORY = "ACCESSORY", "Accessory"
        STATIONERY = "STATIONERY", "Stationery"
        SPARE_PART = "SPARE_PART", "Spare Part"
        OTHER = "OTHER", "Other"

    sku = models.CharField("SKU", max_length=40, unique=True)
    name = models.CharField(max_length=150)
    item_type = models.CharField(max_length=20, choices=ItemType.choices, db_index=True)
    quantity = models.PositiveIntegerField(default=0)
    threshold = models.PositiveIntegerField(default=5, help_text="Re-order level: at or below this is 'low stock'.")
    unit = models.CharField(max_length=20, default="pcs")
    unit_cost = models.DecimalField(
        max_digits=10, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(0)]
    )
    location = models.CharField(max_length=150, blank=True)
    supplier = models.CharField(max_length=150, blank=True)
    notes = models.TextField(blank=True)

    objects = InventoryItemQuerySet.as_manager()

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} ({self.sku})"

    @property
    def is_low_stock(self):
        return self.quantity <= self.threshold


class StockTransaction(models.Model):
    """Immutable ledger entry: every stock movement adjusts InventoryItem.quantity."""

    class Type(models.TextChoices):
        IN = "IN", "Stock In"
        OUT = "OUT", "Stock Out"

    item = models.ForeignKey(InventoryItem, on_delete=models.CASCADE, related_name="transactions")
    transaction_type = models.CharField(max_length=3, choices=Type.choices)
    quantity = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    issued_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="stock_issued",
        help_text="For Stock Out: who received the items.",
    )
    performed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="stock_transactions",
    )
    note = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        sign = "+" if self.transaction_type == self.Type.IN else "-"
        return f"{sign}{self.quantity} {self.item.name}"

    def clean(self):
        super().clean()
        if (
            self._state.adding
            and self.transaction_type == self.Type.OUT
            and self.item_id
            and self.quantity
            and self.quantity > self.item.quantity
        ):
            raise ValidationError(
                {"quantity": f"Only {self.item.quantity} {self.item.unit} of {self.item.name} in stock."}
            )

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValidationError("Stock transactions are immutable; record a new transaction instead.")
        with transaction.atomic():
            item = InventoryItem.objects.select_for_update().get(pk=self.item_id)
            if self.transaction_type == self.Type.OUT:
                if self.quantity > item.quantity:
                    raise ValidationError(f"Only {item.quantity} {item.unit} of {item.name} in stock.")
                item.quantity = F("quantity") - self.quantity
            else:
                item.quantity = F("quantity") + self.quantity
            item.save(update_fields=["quantity", "updated_at"])
            super().save(*args, **kwargs)
        self.item.refresh_from_db(fields=["quantity"])
