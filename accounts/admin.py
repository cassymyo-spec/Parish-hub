from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.forms import UserCreationForm

from .models import ActivityLog, OrganizationMembership, Role, User


class AdminUserCreationForm(UserCreationForm):
    class Meta:
        model = User
        fields = ("email", "first_name", "last_name")


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    add_form = AdminUserCreationForm
    ordering = ("last_name", "first_name")
    list_display = ("email", "full_name", "user_type", "role", "parish", "is_active")
    list_filter = ("user_type", "is_active", "role", "parish")
    search_fields = ("email", "first_name", "last_name")
    fieldsets = (
        (None, {"fields": ("email", "password")}),
        ("Person", {"fields": ("first_name", "last_name", "phone", "user_type", "clergy_title", "position")}),
        ("Access", {"fields": ("parish", "main_church_access", "outstations", "role", "is_active", "is_staff", "is_superuser", "must_change_password")}),
    )
    add_fieldsets = (
        (None, {"classes": ("wide",), "fields": ("email", "first_name", "last_name", "password1", "password2")}),
    )
    filter_horizontal = ("outstations",)


admin.site.register(Role)
admin.site.register(ActivityLog)

admin.site.register(OrganizationMembership)
