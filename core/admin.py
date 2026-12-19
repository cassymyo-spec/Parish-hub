from django.contrib import admin

from .models import Outstation, Parish


class OutstationInline(admin.TabularInline):
    model = Outstation
    extra = 0


@admin.register(Parish)
class ParishAdmin(admin.ModelAdmin):
    list_display = ("name", "diocese", "is_active")
    inlines = [OutstationInline]
