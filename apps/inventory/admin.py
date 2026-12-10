from django.contrib import admin
from django.utils.html import format_html

from .models import InventoryItem, StockTransaction


class StockLevelFilter(admin.SimpleListFilter):
    title = "stock level"
    parameter_name = "stock"

    def lookups(self, request, model_admin):
        return [("low", "Low stock (≤ threshold)"), ("out", "Out of stock"), ("ok", "In stock")]

    def queryset(self, request, queryset):
        if self.value() == "low":
            return queryset.low_stock()
        if self.value() == "out":
            return queryset.filter(quantity=0)
        if self.value() == "ok":
            return queryset.in_stock()
        return queryset


class StockTransactionInline(admin.TabularInline):
    model = StockTransaction
    extra = 0
    can_delete = False
    fields = ("created_at", "transaction_type", "quantity", "issued_to", "performed_by", "note")
    readonly_fields = fields
    ordering = ("-created_at",)
    max_num = 0  # history only; add movements from the Stock transactions page
    show_change_link = False


@admin.register(InventoryItem)
class InventoryItemAdmin(admin.ModelAdmin):
    list_display = ("sku", "name", "item_type", "quantity", "unit", "threshold", "stock_badge", "location")
    list_display_links = ("sku", "name")
    list_filter = (StockLevelFilter, "item_type", "location", "supplier")
    search_fields = ("sku", "name", "supplier", "location")
    ordering = ("name",)
    list_editable = ("threshold",)
    readonly_fields = ("created_at", "updated_at")
    inlines = (StockTransactionInline,)

    def get_readonly_fields(self, request, obj=None):
        # Once created, quantity may only change via stock transactions (audit trail).
        ro = list(super().get_readonly_fields(request, obj))
        return ro + ["quantity"] if obj else ro

    @admin.display(description="Stock")
    def stock_badge(self, obj):
        if obj.quantity == 0:
            color, label = "#dc2626", "Out"
        elif obj.is_low_stock:
            color, label = "#d97706", "Low"
        else:
            color, label = "#16a34a", "OK"
        return format_html(
            '<span style="color:#fff;background:{};padding:2px 8px;border-radius:10px;font-size:11px">{}</span>',
            color,
            label,
        )


@admin.register(StockTransaction)
class StockTransactionAdmin(admin.ModelAdmin):
    list_display = ("created_at", "item", "transaction_type", "quantity", "issued_to", "performed_by", "note")
    list_filter = ("transaction_type", "item__item_type", "created_at")
    search_fields = ("item__name", "item__sku", "note", "issued_to__username")
    ordering = ("-created_at",)
    date_hierarchy = "created_at"
    autocomplete_fields = ("item", "issued_to")
    list_select_related = ("item", "issued_to", "performed_by")
    exclude = ("performed_by",)

    def has_change_permission(self, request, obj=None):
        return False  # ledger entries are immutable

    def save_model(self, request, obj, form, change):
        obj.performed_by = request.user
        super().save_model(request, obj, form, change)
