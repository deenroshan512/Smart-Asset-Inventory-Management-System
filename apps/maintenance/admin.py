from django.contrib import admin

from .models import RepairTicket


@admin.register(RepairTicket)
class RepairTicketAdmin(admin.ModelAdmin):
    list_display = (
        "ticket_number",
        "issue",
        "asset",
        "status",
        "priority",
        "assigned_technician",
        "reported_by",
        "created_at",
        "resolved_at",
    )
    list_display_links = ("ticket_number", "issue")
    list_filter = ("status", "priority", "assigned_technician", "asset__asset_type", "created_at")
    search_fields = ("issue", "description", "asset__asset_tag", "asset__name", "asset__serial_number")
    ordering = ("-created_at",)
    date_hierarchy = "created_at"
    autocomplete_fields = ("asset", "reported_by", "assigned_technician")
    list_select_related = ("asset", "reported_by", "assigned_technician")
    readonly_fields = ("resolved_at", "created_at", "updated_at")
    actions = ("mark_in_progress", "mark_resolved", "mark_closed", "assign_to_me")
    fieldsets = (
        (None, {"fields": ("asset", "issue", "description")}),
        ("Workflow", {"fields": ("status", "priority", "reported_by", "assigned_technician")}),
        ("Resolution", {"fields": ("resolution_notes", "repair_cost", "resolved_at")}),
        ("Audit", {"fields": ("created_at", "updated_at"), "classes": ("collapse",)}),
    )

    def save_model(self, request, obj, form, change):
        if not change and not obj.reported_by_id:
            obj.reported_by = request.user
        super().save_model(request, obj, form, change)

    def _set_status(self, request, queryset, status):
        # Save one by one so resolved_at and asset status signals run.
        for ticket in queryset:
            ticket.status = status
            ticket.save()
        self.message_user(request, f"{queryset.count()} ticket(s) set to {RepairTicket.Status(status).label}.")

    @admin.action(description="Set status: In Progress")
    def mark_in_progress(self, request, queryset):
        self._set_status(request, queryset, RepairTicket.Status.IN_PROGRESS)

    @admin.action(description="Set status: Resolved")
    def mark_resolved(self, request, queryset):
        self._set_status(request, queryset, RepairTicket.Status.RESOLVED)

    @admin.action(description="Set status: Closed")
    def mark_closed(self, request, queryset):
        self._set_status(request, queryset, RepairTicket.Status.CLOSED)

    @admin.action(description="Assign selected tickets to me")
    def assign_to_me(self, request, queryset):
        updated = queryset.update(assigned_technician=request.user)
        self.message_user(request, f"{updated} ticket(s) assigned to you.")
