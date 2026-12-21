from django.contrib import admin
from .models import GovernanceSettings, LeadershipAppointment, LeadershipCommittee

@admin.register(GovernanceSettings)
class GovernanceSettingsAdmin(admin.ModelAdmin):
    list_display = ("tenure_years", "updated_at")

@admin.register(LeadershipCommittee)
class LeadershipCommitteeAdmin(admin.ModelAdmin):
    list_display = ("name", "scope_type", "term_start", "term_end", "tenure_years", "status", "completed_on")
    list_filter = ("scope_type", "status")
    search_fields = ("name",)

@admin.register(LeadershipAppointment)
class LeadershipAppointmentAdmin(admin.ModelAdmin):
    list_display = ("congregant", "position", "committee", "appointed_on")
    list_filter = ("position", "committee__scope_type")
    search_fields = ("congregant__first_name", "congregant__last_name")
