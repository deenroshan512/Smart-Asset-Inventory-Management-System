from django.contrib import admin
from django.utils import timezone

from .models import Assignment


class ActiveFilter(admin.SimpleListFilter):
    title = "state"
    parameter_name = "state"

    def lookups(self, request, model_admin):
        return [("active", "Currently assigned"), ("returned", "Returned"), ("overdue", "Overdue")]

    def queryset(self, request, queryset):
        if self.value() == "active":
            return queryset.active()
        if self.value() == "returned":
            return queryset.returned()
        if self.value() == "overdue":
            return queryset.active().filter(expected_return_date__lt=timezone.localdate())
        return queryset


@admin.register(Assignment)
class AssignmentAdmin(admin.ModelAdmin):
    list_display = (
        "asset",
        "employee",
        "date_assigned",
        "expected_return_date",
        "date_returned",
        "is_active",
        "assigned_by",
    )
    list_filter = (ActiveFilter, "asset__asset_type", "employee__department", "date_assigned")
    search_fields = (
        "asset__asset_tag",
        "asset__name",
        "asset__serial_number",
        "employee__username",
        "employee__first_name",
        "employee__last_name",
    )
    ordering = ("-date_assigned",)
    date_hierarchy = "date_assigned"
    autocomplete_fields = ("asset", "employee", "assigned_by")
    list_select_related = ("asset", "employee", "assigned_by")
    readonly_fields = ("created_at", "updated_at")
    actions = ("mark_returned",)

    @admin.display(boolean=True, description="Active")
    def is_active(self, obj):
        return obj.is_active

    def save_model(self, request, obj, form, change):
        if not change and not obj.assigned_by_id:
            obj.assigned_by = request.user
        super().save_model(request, obj, form, change)

    @admin.action(description="Mark selected assignments as returned today")
    def mark_returned(self, request, queryset):
        count = 0
        for assignment in queryset.active():
            assignment.mark_returned()  # goes through save() so asset status syncs
            count += 1
        self.message_user(request, f"{count} assignment(s) marked as returned.")
