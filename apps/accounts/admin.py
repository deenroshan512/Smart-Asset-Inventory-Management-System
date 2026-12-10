from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import User


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    list_display = ("username", "get_full_name", "email", "role", "department", "employee_id", "is_active")
    list_filter = ("role", "department", "is_active", "is_staff")
    search_fields = ("username", "first_name", "last_name", "email", "employee_id", "department")
    ordering = ("username",)

    fieldsets = BaseUserAdmin.fieldsets + (
        ("Organisation", {"fields": ("role", "employee_id", "department", "phone")}),
    )
    add_fieldsets = BaseUserAdmin.add_fieldsets + (
        ("Organisation", {"fields": ("first_name", "last_name", "email", "role", "employee_id", "department")}),
    )

    @admin.display(description="Full name", ordering="first_name")
    def get_full_name(self, obj):
        return obj.get_full_name()
