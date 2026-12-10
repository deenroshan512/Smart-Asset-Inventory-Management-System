from django.contrib import admin, messages
from django.utils import timezone
from django.utils.html import format_html

from apps.assignments.models import Assignment
from apps.maintenance.models import RepairTicket

from .models import Asset

STATUS_COLORS = {
    Asset.Status.AVAILABLE: "#16a34a",
    Asset.Status.ASSIGNED: "#2563eb",
    Asset.Status.UNDER_REPAIR: "#d97706",
    Asset.Status.RETIRED: "#6b7280",
    Asset.Status.LOST: "#dc2626",
}


class WarrantyFilter(admin.SimpleListFilter):
    title = "warranty"
    parameter_name = "warranty"

    def lookups(self, request, model_admin):
        return [("active", "Under warranty"), ("expired", "Expired"), ("none", "No warranty info")]

    def queryset(self, request, queryset):
        today = timezone.localdate()
        if self.value() == "active":
            return queryset.filter(warranty_expiry__gte=today)
        if self.value() == "expired":
            return queryset.filter(warranty_expiry__lt=today)
        if self.value() == "none":
            return queryset.filter(warranty_expiry__isnull=True)
        return queryset


class AssignmentInline(admin.TabularInline):
    model = Assignment
    fk_name = "asset"
    extra = 0
    fields = ("employee", "date_assigned", "expected_return_date", "date_returned", "condition_on_return")
    autocomplete_fields = ("employee",)
    show_change_link = True
    ordering = ("-date_assigned",)


class RepairTicketInline(admin.TabularInline):
    model = RepairTicket
    extra = 0
    fields = ("issue", "status", "priority", "assigned_technician", "created_at")
    readonly_fields = ("created_at",)
    autocomplete_fields = ("assigned_technician",)
    show_change_link = True


@admin.register(Asset)
class AssetAdmin(admin.ModelAdmin):
    list_display = (
        "asset_tag",
        "name",
        "asset_type",
        "serial_number",
        "colored_status",
        "current_holder",
        "purchase_date",
        "location",
    )
    list_display_links = ("asset_tag", "name")
    list_filter = ("status", "asset_type", WarrantyFilter, "brand", "location", "purchase_date")
    search_fields = ("asset_tag", "name", "serial_number", "brand", "model_number", "location")
    ordering = ("asset_tag",)
    date_hierarchy = "purchase_date"
    list_per_page = 25
    readonly_fields = ("created_at", "updated_at")
    inlines = (AssignmentInline, RepairTicketInline)
    actions = ("mark_retired", "mark_lost", "recalculate_status")
    fieldsets = (
        (None, {"fields": ("asset_tag", "name", "asset_type", "status")}),
        ("Details", {"fields": ("brand", "model_number", "serial_number", "location", "notes")}),
        ("Purchase", {"fields": ("purchase_date", "purchase_cost", "warranty_expiry")}),
        ("Audit", {"fields": ("created_at", "updated_at"), "classes": ("collapse",)}),
    )

    def get_queryset(self, request):
        return super().get_queryset(request).prefetch_related("assignments__employee")

    @admin.display(description="Status", ordering="status")
    def colored_status(self, obj):
        return format_html(
            '<span style="color:#fff;background:{};padding:2px 8px;border-radius:10px;font-size:11px">{}</span>',
            STATUS_COLORS.get(obj.status, "#6b7280"),
            obj.get_status_display(),
        )

    @admin.display(description="Assigned to")
    def current_holder(self, obj):
        # Uses the prefetched assignments to avoid N+1 queries.
        active = [a for a in obj.assignments.all() if a.date_returned is None]
        return active[0].employee if active else "-"

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        form.instance.refresh_status()

    @admin.action(description="Mark selected assets as Retired")
    def mark_retired(self, request, queryset):
        self._set_manual_status(request, queryset, Asset.Status.RETIRED)

    @admin.action(description="Mark selected assets as Lost")
    def mark_lost(self, request, queryset):
        self._set_manual_status(request, queryset, Asset.Status.LOST)

    @admin.action(description="Recalculate status from assignments & tickets")
    def recalculate_status(self, request, queryset):
        for asset in queryset:
            asset.status = Asset.Status.AVAILABLE  # clear any manual status, then derive
            asset.status = asset.compute_status()
            asset.save(update_fields=["status", "updated_at"])
        self.message_user(request, f"Recalculated status for {queryset.count()} asset(s).")

    def _set_manual_status(self, request, queryset, status):
        blocked = queryset.filter(assignments__date_returned__isnull=True).distinct()
        if blocked.exists():
            self.message_user(
                request,
                "Skipped assets that are still assigned: " + ", ".join(a.asset_tag for a in blocked),
                level=messages.WARNING,
            )
        updated = queryset.exclude(pk__in=blocked).update(status=status, updated_at=timezone.now())
        self.message_user(request, f"{updated} asset(s) marked as {Asset.Status(status).label}.")
