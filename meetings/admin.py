from django.contrib import admin
from .models import Meeting, MeetingAgendaItem, MeetingAttendance, MeetingMinutes, MeetingMinutesRevision, Resolution, ActionItem

class AgendaInline(admin.TabularInline):
    model = MeetingAgendaItem
    extra = 0
class AttendanceInline(admin.TabularInline):
    model = MeetingAttendance
    extra = 0
class ResolutionInline(admin.TabularInline):
    model = Resolution
    extra = 0

@admin.register(Meeting)
class MeetingAdmin(admin.ModelAdmin):
    list_display = ("title", "scope_type", "starts_at", "status")
    list_filter = ("scope_type", "status", "starts_at")
    search_fields = ("title", "meeting_type", "venue")
    inlines = (AgendaInline, AttendanceInline, ResolutionInline)

admin.site.register((MeetingMinutes, MeetingMinutesRevision, ActionItem))
